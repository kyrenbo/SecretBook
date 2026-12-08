"""本地静态文件服务——绕过 WebView2 file:// 挂起问题（仅绑 127.0.0.1）。"""
from __future__ import annotations

import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_STATIC = Path(__file__).resolve().parent / 'static'


class _Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(_STATIC), **kw)

    def log_message(self, fmt, *args):   # 静默访问日志
        pass


def serve_static() -> tuple[str, threading.Thread]:
    """起本地服务，返回 (base_url, server_thread)"""
    server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)   # 随机空闲端口
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    return f'http://127.0.0.1:{port}', server
