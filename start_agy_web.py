#!/usr/bin/env python3
"""Start Antigravity Mobile Web Proxy (HTTPS+HTTP/2 on 8790) + Windows frpc."""
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER_JS = ROOT / "web-poc" / "server.js"
TOKEN_FILE = ROOT / "web-poc" / ".mobile-web" / "auth_token"
LS_CACHE = ROOT / "last_ls.txt"
FRPC_EXE = ROOT / "frpc" / "frpc.exe"
FRPC_CFG = ROOT / "frpc.toml"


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


def parse_frpc_cfg() -> tuple[str, str]:
    if not FRPC_CFG.exists():
        return "<公网IP>", "3802"
    txt = FRPC_CFG.read_text(encoding="utf-8")
    ip_m = re.search(r'serverAddr\s*=\s*"([^"]+)"', txt)
    port_m = re.search(r"remotePort\s*=\s*(\d+)", txt)
    return (ip_m.group(1) if ip_m else "<公网IP>"), (port_m.group(1) if port_m else "3802")


def main():
    addr, csrf = get_ls_info()
    if not addr or not csrf:
        print("未检测到 ANTIGRAVITY_LS_ADDRESS / ANTIGRAVITY_CSRF_TOKEN。")
        print("请先在 Antigravity 内置终端运行一次本脚本以自动获取并缓存连接信息。")
        sys.exit(1)

    env = os.environ.copy()
    env["PORT"] = "8790"
    env["MOBILE_UI"] = "1"
    env["AG_ATTACH_URL"] = f"http://{addr}"
    env["AG_CSRF_TOKEN"] = csrf

    print(f"[agy-web] 挂接本机 Antigravity: http://{addr}", flush=True)
    web_proc = subprocess.Popen(["node", str(SERVER_JS)], env=env)
    frp_proc = subprocess.Popen([str(FRPC_EXE), "-c", str(FRPC_CFG)]) if FRPC_EXE.exists() and FRPC_CFG.exists() else None

    ip, rport = parse_frpc_cfg()
    pw = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.exists() else "(见启动日志)"
    print("=" * 60, flush=True)
    print(f"手机端访问地址 (FRP): https://{ip}:{rport}/", flush=True)
    print("电脑本机访问地址:     https://127.0.0.1:8790/", flush=True)
    print(f"登录密码:             {pw}", flush=True)
    print("=" * 60, flush=True)

    def stop(*_):
        for p in (frp_proc, web_proc):
            if p and p.poll() is None:
                p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    while True:
        if web_proc.poll() is not None:
            stop()
        if frp_proc and frp_proc.poll() is not None:
            time.sleep(3)
            frp_proc = subprocess.Popen([str(FRPC_EXE), "-c", str(FRPC_CFG)])
        time.sleep(2)


if __name__ == "__main__":
    main()
