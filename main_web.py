"""SecretBook Web UI 入口——本地服务 + Edge --app 窗口（零 pywebview）。"""
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from webui.bridge import Bridge
from webui.server import start_server, watchdog

EDGE_CANDIDATES = (
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
)


def find_edge() -> str | None:
    for c in EDGE_CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def main():
    bridge = Bridge()
    base_url, server = start_server(bridge)

    threading.Thread(target=watchdog, args=(server,), daemon=True).start()

    edge = find_edge()
    if edge:
        # --app 模式：无地址栏独立窗口 + 独立临时配置（不污染用户浏览器）
        profile = tempfile.mkdtemp(prefix='secretbook-edge-')
        subprocess.Popen([
            edge, f'--app={base_url}/index.html',
            f'--user-data-dir={profile}',
            '--no-first-run', '--no-default-browser-check',
            '--disable-sync',   # Edge 同步推广弹窗会把整个应用盖住
            '--window-size=1180,740',
        ])
    else:
        print('未找到 Edge，请在浏览器打开:', base_url)

    server.serve_forever()   # 心跳看门狗在窗口关闭后负责退出进程


if __name__ == '__main__':
    main()
