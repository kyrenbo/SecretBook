"""SecretBook Web UI 入口——本地服务 + Edge --app 窗口（零 pywebview）。

用法：
    python main_web.py              # 正常启动（真实密码库）
    python main_web.py --selftest   # 视觉验收：隔离的临时数据目录 + 演示账户自动登录
    python main_web.py --no-window  # 只起服务并打印入口地址（用自带浏览器调试）

入口地址带本次会话令牌（URL fragment），前端读取后立即从地址栏抹掉。
"""
from __future__ import annotations

import argparse
import os
import shutil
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

# 独立且固定的浏览器配置目录：不污染用户浏览器；也不用 mkdtemp——那会每启动一次
# 就在临时目录里泄漏一份配置（此前从未清理）
PROFILE_DIR = Path(tempfile.gettempdir()) / 'secretbook-edge-profile'

# 自测数据目录：固定的隔离位置，每次 --selftest 启动时清空重建。
# 不用 mkdtemp——进程被强杀（关终端 / 任务管理器）时清理代码不会执行，目录会一直累积
SELFTEST_DIR = Path(tempfile.gettempdir()) / 'secretbook-selftest'


def find_edge() -> str | None:
    for c in EDGE_CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def launch_edge(url: str) -> bool:
    """以 --app 模式打开独立窗口；找不到 Edge 时返回 False。"""
    edge = find_edge()
    if not edge:
        return False
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([
        edge, f'--app={url}',
        f'--user-data-dir={PROFILE_DIR}',
        '--no-first-run', '--no-default-browser-check',
        '--disable-sync',   # Edge 同步推广弹窗会把整个应用盖住
        '--window-size=1180,740',
    ])
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description='SecretBook Web 版')
    parser.add_argument('--selftest', action='store_true',
                        help='视觉验收模式：隔离的临时数据目录 + 演示账户自动登录（不触碰真实密码库）')
    parser.add_argument('--no-window', action='store_true',
                        help='不打开窗口，只打印入口地址')
    args = parser.parse_args()

    data_dir = None
    if args.selftest:
        # 演示账户的密码是公开的——绝不能注册进真实密码库
        shutil.rmtree(SELFTEST_DIR, ignore_errors=True)   # 每次启动清空重建
        data_dir = str(SELFTEST_DIR)
        # flush：输出被重定向 / 管道接管时也要立刻可见（Python 对管道默认全缓冲）
        print(f'[自测模式] 数据目录（隔离，启动时清空重建）: {data_dir}', flush=True)

    bridge = Bridge(data_dir)
    _base, server = start_server(bridge, selftest=args.selftest)
    threading.Thread(target=watchdog, args=(server,), daemon=True).start()

    url = server.app_url('?demo=1' if args.selftest else '')
    if args.no_window or not launch_edge(url):
        print('请在浏览器打开（地址含本次会话令牌，勿外传）:', url, flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n已退出。', flush=True)
    finally:
        server.shutdown()
        server.server_close()
        if data_dir:
            shutil.rmtree(data_dir, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
