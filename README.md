# Windows Antigravity 手机端远程访问（开箱即用版）

将 **Windows 本机正在运行的 Antigravity** 通过内置的 HTTP/2 反向代理 + `frpc` 内网穿透暴露到手机浏览器，实现**随时用手机和电脑本机 Antigravity 实时对话**（支持中文界面、手机抽屉排版、密码登录、365 天免重登）。

---

## 环境要求

- Windows 10 / 11（已安装并打开 Antigravity）
- **Node.js**（18+）、**Python 3**、**Git for Windows**（含 `openssl.exe`）
- 一台带公网 IP 的 FRP 服务端（`frps`，需放行 `7000/tcp` 与映射端口如 `3802/tcp`）

---

## 3 步快速部署

### 1. 克隆本项目

```powershell
git clone https://github.com/feicai922/win-antigravity-mobile.git
cd win-antigravity-mobile
```

### 2. 运行一键配置脚本 `setup.ps1`

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

按提示输入你的 **公网 FRP IP**、**FRP Token** 和你想设置的 **网页登录密码**（默认 `admin123`），脚本会自动完成：
1. 下载 Windows 版 `frpc.exe` 到 `frpc/`；
2. 生成 `frpc.toml`（默认将本地 `8790` 映射到公网 `3802`）；
3. 保存网页登录密码到 `web-poc/.mobile-web/auth_token`；
4. 生成包含你公网 IP 的自签 SAN 证书，并导入 Windows 当前用户受信任根证书（弹出安全警告时点 **「是」**）。

### 3. 启动服务

- **首次启动**：在 **Antigravity 内置终端** 里执行一次（用于自动获取并缓存本机语言服务器端口与 CSRF Token）：
  ```powershell
  python start_agy_web.py
  ```
- **以后启动**：直接双击 **`启动 Antigravity 手机端.bat`** 即可。

---

## 手机与电脑访问

- **手机浏览器**：打开 `https://<你的公网FRP服务器IP>:3802/`  
  （首次打开若提示自签证书警告，点「高级 → 继续前往」后输入密码即可）
- **电脑浏览器**：打开 `https://127.0.0.1:8790/` 或 `https://<你的公网FRP服务器IP>:3802/`

---

## 原理说明

- `web-poc/server.js`：基于开源 `antigravity-client` 改造的 Windows 适配版代理：
  - 支持连接 Windows 本机明文 HTTP 语言服务器（`AG_ATTACH_URL=http://...`）；
  - 自动在 HTML 中注入 `window.__APP_CONFIG__.csrfToken` 与请求头 CSRF；
  - 对外提供 **HTTPS + HTTP/2** 多路复用（解决浏览器 HTTP/1.1 最多 6 并发连接被流式 RPC 堵死的问题）。
