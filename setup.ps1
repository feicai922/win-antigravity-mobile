param(
  [string]$FrpIp = "",
  [int]$FrpPort = 7000,
  [string]$FrpToken = "",
  [int]$RemotePort = 3802,
  [string]$LoginPassword = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not $FrpIp) { $FrpIp = Read-Host "请输入公网 FRP 服务器 IP" }
if (-not $FrpToken) { $FrpToken = Read-Host "请输入 FRP 连接 Token (auth.token)" }
if (-not $LoginPassword) {
  $LoginPassword = Read-Host "请设置手机端网页登录密码 (直接回车默认 admin123)"
  if (-not $LoginPassword) { $LoginPassword = "admin123" }
}

# 1. 下载 frpc.exe
$FrpcDir = Join-Path $Root "frpc"
New-Item -ItemType Directory -Force -Path $FrpcDir | Out-Null
$FrpcExe = Join-Path $FrpcDir "frpc.exe"
if (-not (Test-Path $FrpcExe)) {
  Write-Host "[1/4] 正在下载 Windows frpc v0.70.1..."
  $ZipPath = Join-Path $FrpcDir "frp.zip"
  $Url = "https://github.com/fatedier/frp/releases/download/v0.70.1/frp_0.70.1_windows_amd64.zip"
  Invoke-WebRequest -Uri $Url -OutFile $ZipPath -UseBasicParsing
  Expand-Archive -Path $ZipPath -DestinationPath $FrpcDir -Force
  $Extracted = Get-ChildItem -Path $FrpcDir -Filter "frpc.exe" -Recurse | Select-Object -First 1
  Copy-Item $Extracted.FullName $FrpcExe -Force
  Remove-Item $ZipPath -Force
}

# 2. 生成 frpc.toml
$FrpcToml = @"
serverAddr = "$FrpIp"
serverPort = $FrpPort
auth.method = "token"
auth.token = "$FrpToken"
loginFailExit = false

[[proxies]]
name = "agy-win"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8790
remotePort = $RemotePort
transport.useEncryption = true
transport.useCompression = true
"@
Set-Content -Path (Join-Path $Root "frpc.toml") -Value $FrpcToml -Encoding UTF8
Write-Host "[2/4] 已生成 frpc.toml ($FrpIp`:$RemotePort -> 127.0.0.1:8790)"

# 3. 写入登录密码
$MobileDir = Join-Path $Root "web-poc\.mobile-web"
New-Item -ItemType Directory -Force -Path $MobileDir | Out-Null
Set-Content -Path (Join-Path $MobileDir "auth_token") -Value $LoginPassword -Encoding ASCII -NoNewline
Write-Host "[3/4] 已保存网页登录密码"

# 4. 生成 SAN 自签证书并导入当前用户受信任根证书
$CertDir = "$env:USERPROFILE\.gemini\web-poc-certs"
New-Item -ItemType Directory -Force -Path $CertDir | Out-Null
$CnfPath = Join-Path $CertDir "openssl.cnf"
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
IP.2 = $FrpIp
"@ | Set-Content -Encoding ASCII $CnfPath

$OpenSsl = "C:\Program Files\Git\usr\bin\openssl.exe"
if (-not (Test-Path $OpenSsl)) { $OpenSsl = "openssl" }
& $OpenSsl req -x509 -new -nodes -keyout "$CertDir\key.pem" -out "$CertDir\cert.pem" -days 3650 -config $CnfPath
Write-Host "[4/4] 正在导入本机受信任根证书（若弹出安全警告请点「是」）..."
certutil -addstore -user Root "$CertDir\cert.pem"

Write-Host "`n配置完成！请在 Antigravity 内置终端运行一次："
Write-Host "  python `"$Root\start_agy_web.py`""
Write-Host "之后随时双击 `"$Root\启动 Antigravity 手机端.bat`" 即可启动。"
