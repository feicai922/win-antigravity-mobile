#!/usr/bin/env python3
"""Start Antigravity Mobile Web Proxy (8790) + Windows frpc tunnel (3802)."""
import os
import re
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

AG_DIR = Path(r"D:\Program Files\antigravity-client")
SERVER_JS = AG_DIR / "web-poc" / "server.js"
TOKEN_FILE = AG_DIR / "web-poc" / ".mobile-web" / "auth_token"
LS_CACHE = AG_DIR / "last_ls.txt"
FRPC_EXE = Path(r"D:\Program Files\frpc\frpc.exe")
FRPC_CFG = Path(r"D:\Program Files\frpc\frpc-agy-win.toml")


def get_auth_token() -> str:
    if TOKEN_FILE.exists():
        t = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if t:
            return t
    t = secrets.token_urlsafe(18)
    TOKEN_FILE.write_text(t, encoding="utf-8")
    return t


def get_ls_info() -> tuple[str, str]:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if addr and csrf:
        LS_CACHE.write_text(f"{addr}\n{csrf}\n", encoding="utf-8")
        return addr, csrf
    if LS_CACHE.exists():
        lines = LS_CACHE.read_text(encoding="utf-8").splitlines()
        if len(lines) >= 2:
            return lines[0].strip(), lines[1].strip()
    return "", ""


def get_remote_port() -> str:
    if FRPC_CFG.exists():
        m = re.search(r"remotePort\s*=\s*(\d+)", FRPC_CFG.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return "3802"


def main():
    addr, csrf = get_ls_info()
    if not addr or not csrf:
        print("未检测到 ANTIGRAVITY_LS_ADDRESS / ANTIGRAVITY_CSRF_TOKEN，请在 Antigravity 终端内运行一次以缓存连接信息。")
        sys.exit(1)

    auth_token = get_auth_token()
    env = os.environ.copy()
    env["PORT"] = "8790"
    env["MOBILE_UI"] = "1"
    env["AG_ATTACH_URL"] = f"http://{addr}"
    env["AG_CSRF_TOKEN"] = csrf
    env["AG_AUTH_TOKEN"] = auth_token

    print(f"[agy-web] 挂接本机 Antigravity: http://{addr}", flush=True)
    web_proc = subprocess.Popen(["node", str(SERVER_JS)], env=env)
    frp_proc = subprocess.Popen([str(FRPC_EXE), "-c", str(FRPC_CFG)])

    rport = get_remote_port()
    print("=" * 60, flush=True)
    print(f"手机端访问地址 (FRP): https://<你的公网FRP服务器IP>:{rport}/?t={auth_token}", flush=True)
    print(f"本机测试地址:         https://127.0.0.1:8790/?t={auth_token}", flush=True)
    print(f"鉴权 Token:           {auth_token}", flush=True)
    print("（注：首次访问自签名 HTTPS 证书需在浏览器/App 中点继续访问）", flush=True)
    print("=" * 60, flush=True)

    def stop(*_):
        for p in (frp_proc, web_proc):
            if p.poll() is None:
                p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    while True:
        if web_proc.poll() is not None:
            print("[agy-web] server.js 已退出，正在退出...", flush=True)
            stop()
        if frp_proc.poll() is not None:
            print("[frpc] frpc.exe 已退出，3 秒后重启...", flush=True)
            time.sleep(3)
            frp_proc = subprocess.Popen([str(FRPC_EXE), "-c", str(FRPC_CFG)])
        time.sleep(2)


if __name__ == "__main__":
    main()
