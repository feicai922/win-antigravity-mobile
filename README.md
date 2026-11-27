# Windows 本机 Antigravity 内网穿透到手机浏览器教程

本文记录如何将 **Windows 本机运行的 Antigravity** 通过反向代理与 FRP 内网穿透暴露到公网，实现**直接用手机浏览器**（或电脑浏览器）远程打开并与本机 Antigravity 实时对话，无需远程桌面。

---

## 一、核心原理与踩坑说明

直接把 Antigravity 语言服务器的本地端口穿透出去会遇到 4 个问题：
1. **缺少浏览器端 Bridge & 手机排版**：桌面版前端依赖 Electron preload，且默认按宽屏桌面排版；
2. **CSRF 注入与校验**：Windows 本机语言服务器（`ANTIGRAVITY_LS_ADDRESS`）默认走明文 `http://127.0.0.1:<port>`，且前端 HTML 里 `window.__APP_CONFIG__.csrfToken` 为空，需要代理层注入 CSRF 请求头与 HTML 里的 `csrfToken`；
3. **HTTP/1.1 6 连接限制（关键）**：Antigravity 前端会同时发起多条长连接流式 RPC（`Subscribe*`）。在纯 HTTP（HTTP/1.1）下，浏览器对同一域名最多只允许 **6 个并发连接**，会导致普通请求（`GetAuthStatus`、`ReadProjects` 等）全部被堵死超时，页面一直卡在「重新连接」。因此代理层**必须启用 HTTPS + HTTP/2 多路复用**；
4. **公网访问门禁**：代理层提供密码/令牌登录页并种下 `HttpOnly; Secure` Cookie（有效期 365 天）。

整体链路：
```text
手机/电脑浏览器 ──(HTTPS + HTTP/2)──▶ 公网 FRP 服务端 (frps) ──▶ 本机 frpc ──▶ 本机 web-poc 代理 (8790) ──▶ 本机 Antigravity LS
```

---

## 二、目录规划（均放在 `D:\Program Files\`）

| 组件 | 路径 |
|---|---|
| Web 反向代理 | `D:\Program Files\antigravity-client\web-poc\` |
| 启动脚本 | `D:\Program Files\antigravity-client\start_agy_web.py` |
| FRP 客户端 | `D:\Program Files\frpc\frpc.exe` 与 `frpc-agy-win.toml` |
| 自签 TLS 证书 | `C:\Users\<用户名>\.gemini\web-poc-certs\` |

---

## 三、部署步骤

### 1. 准备 `web-poc` 代理并适配 Windows

将 `antigravity-client` 编译产物中的 `dist/src/server/web-poc/`（`server.js`、`mobile.css`、`mobile.js`、`preload-shim.js`、`locale-zh.js`）复制到 `D:\Program Files\antigravity-client\web-poc\`。

Windows 本机语言服务器是明文 HTTP，需对 `server.js` 做 3 处小改动：

1. **支持 HTTP 上游**（当 `AG_ATTACH_URL` 为 `http://` 时走 `http.request` 与 `http.Agent`，并同时注入 `x-codeium-csrf-token` 和 `x-antigravity-csrf-token`）：
   ```js
   const http = __importStar(require("http"));
   // ...
   const u = new URL(ATTACH_URL);
   upstreamProto = u.protocol || "https:";
   upstreamHost = u.hostname;
   upstreamPort = Number(u.port || (upstreamProto === "http:" ? 80 : 443));
   const upstreamIsHttp = upstreamProto === "http:";
   const agent = upstreamIsHttp
       ? new http.Agent({ maxSockets: Infinity, keepAlive: true })
       : new https.Agent({ rejectUnauthorized: false, maxSockets: Infinity, keepAlive: true });
   ```
2. **注入 `window.__APP_CONFIG__.csrfToken`**（否则浏览器报 `Missing LS CSRF token cookie` 并白屏）：
   ```js
   let html = Buffer.concat(chunks).toString("utf-8");
   if (csrf) {
       html = html.replace('"csrfToken":""', `"csrfToken":${JSON.stringify(csrf)}`);
   }
   const buf = Buffer.from(injectShim(html, req), "utf-8");
   ```
3. **保持 HTTPS + HTTP/2 服务端**（`http2.createSecureServer({ key, cert, allowHTTP1: true }, handler)`），Cookie 保留 `HttpOnly; Secure; SameSite=Lax`。

### 2. 生成带公网 IP 的自签 SAN 证书（并让本机信任）

用 OpenSSL（可使用 Git 自带的 `C:\Program Files\Git\usr\bin\openssl.exe`）生成同时包含 `localhost`、`127.0.0.1` 和服务器公网 IP 的证书：

```powershell
$certDir = "$env:USERPROFILE\.gemini\web-poc-certs"
New-Item -ItemType Directory -Force -Path $certDir | Out-Null

@"
[req]
default_bits = 2048
prompt = no
default_md = sha256
distinguished_name = dn
x509_extensions = v3_req

[dn]
CN = Antigravity Local Web

[v3_req]
basicConstraints = critical, CA:TRUE
keyUsage = critical, keyCertSign, cRLSign, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = localhost
IP.1 = 127.0.0.1
IP.2 = <你的公网FRP服务器IP>
"@ | Set-Content -Encoding ASCII "$certDir\openssl.cnf"

& "C:\Program Files\Git\usr\bin\openssl.exe" req -x509 -new -nodes `
  -keyout "$certDir\key.pem" -out "$certDir\cert.pem" `
  -days 3650 -config "$certDir\openssl.cnf"

# 导入当前用户受信任根证书（会弹出确认框，点「是」即可，无需管理员权限）
certutil -addstore -user Root "$certDir\cert.pem"
```

### 3. 设置固定登录密码

在 `D:\Program Files\antigravity-client\web-poc\.mobile-web\auth_token` 中写入你自己的登录密码（例如 `你的密码`，不要使用随机难记的长串）。

### 4. 配置 Windows `frpc`

1. 从 FRP Release 下载 `frp_<version>_windows_amd64.zip`，解压 `frpc.exe` 到 `D:\Program Files\frpc\frpc.exe`。
2. 新建 `D:\Program Files\frpc\frpc-agy-win.toml`：
   ```toml
   serverAddr = "<公网FRP服务器IP>"
   serverPort = 7000
   auth.method = "token"
   auth.token = "<FRP连接Token>"
   loginFailExit = false

   [[proxies]]
   name = "agy-win"
   type = "tcp"
   localIP = "127.0.0.1"
   localPort = 8790
   remotePort = 3802
   transport.useEncryption = true
   transport.useCompression = true
   ```
3. 在公网云服务器的防火墙/安全组中放行 `3802/tcp`（以及 `7000/tcp`）。

### 5. 一键启动脚本

使用 `D:\Program Files\antigravity-client\start_agy_web.py` 同时拉起 `node web-poc/server.js`（传入 `PORT=8790`、`MOBILE_UI=1`、`AG_ATTACH_URL=http://$ANTIGRAVITY_LS_ADDRESS`、`AG_CSRF_TOKEN=$ANTIGRAVITY_CSRF_TOKEN`）和 `frpc.exe`，并配合批处理 `启动 Antigravity 手机端.bat` 一键启动：

```bat
@echo off
cd /d "D:\Program Files\antigravity-client"
python "D:\Program Files\antigravity-client\start_agy_web.py"
pause
```

---

## 四、手机与电脑使用方式

- **手机浏览器访问**：
  ```text
  https://<你的公网FRP服务器IP>:3802/
  ```
  - 首次打开自签 HTTPS 证书时，在手机浏览器提示页面点 **「高级 → 继续前往（不安全）」** 即可（也可把 `cert.pem` 发到手机安装到系统受信任证书）。
  - 在登录页输入你在 `.mobile-web\auth_token` 中设置的密码，点击进入后浏览器会保存 `ag_auth` Cookie（365 天免重登）。
- **电脑浏览器访问**：
  - 本机直连：`https://127.0.0.1:8790/`
  - 公网地址：`https://<你的公网FRP服务器IP>:3802/`
  - 由于第 2 步已用 `certutil` 导入根证书，电脑浏览器可直接绿锁打开。

---

## 五、常见问题排查

| 现象 | 原因 | 解决方法 |
|---|---|---|
| 打开纯白屏且提示证书错误 | 使用了自签 HTTPS 且浏览器未放行 | 本机跑 `certutil -addstore -user Root`，手机浏览器点「高级 → 继续前往」 |
| 登录后纯白屏，控制台报 `Missing LS CSRF token cookie` | 上游返回 HTML 中 `csrfToken` 为空 | 确认 `server.js` 已把 `"csrfToken":""` 替换为真实的 `csrf` |
| 界面能出来但一直显示「重新连接」 | 用了纯 HTTP（HTTP/1.1），被浏览器 6 并发连接限制堵死 | 必须用 `https://`（HTTP/2 多路复用），不要用 `http://` |
| 换了新的公网 FRP 服务器 | 服务端 IP 或 Token 变了 | 更新 `frpc-agy-win.toml` 的 `serverAddr` / `auth.token`，并把新 IP 加进 `openssl.cnf` 重新签发证书 |
