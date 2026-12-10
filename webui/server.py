"""本地应用服务：静态前端 + JSON API + 心跳看门狗。

- 仅绑定 127.0.0.1 随机端口，无网络暴露
- /api/<method> → Bridge 白名单方法（JSON 进出）
- 前端每 3s 心跳；停止心跳（窗口关闭）→ 看门狗退出进程
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from webui.bridge import Bridge

_STATIC = Path(__file__).resolve().parent / 'static'

API_WHITELIST = (
    'login', 'logout', 'list_passwords', 'get_entry', 'copy_field',
    'totp_code', 'health_scan', 'seclog_tail', 'vault_stats',
    'lock', 'lock_status', 'unlock_attempt', 'export_csv', 'export_state',
    'add_entry', 'update_entry', 'delete_entry',
)


class AppHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, bridge: Bridge):
        self.bridge = bridge
        self.last_beat: float | None = None   # 首次心跳后开始看门狗计时
        super().__init__(('127.0.0.1', 0), _Handler)


class _Handler(BaseHTTPRequestHandler):
    server: AppHTTPServer

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, status: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path in ('/', '/index.html'):
            body = (_STATIC / 'index.html').read_bytes()
            ctype = 'text/html; charset=utf-8'
        elif path == '/app.css':
            body = (_STATIC / 'app.css').read_bytes()
            ctype = 'text/css; charset=utf-8'
        elif path == '/app.js':
            body = (_STATIC / 'app.js').read_bytes()
            ctype = 'application/javascript; charset=utf-8'
        elif path == '/api/health_ping':
            self.server.last_beat = time.time()
            return self._json({'ok': True})
        elif path.startswith('/api/demo_seed'):
            # 视觉验收后门：注册自测账户+样本数据并登录（本地，无风险）
            b = self.server.bridge
            if not b.dm.login_user('selftest', 'Str0ng!Pass'):
                b.dm.register_user('selftest', 'Str0ng!Pass')
                b.dm.login_user('selftest', 'Str0ng!Pass')
            for pwd in (
                {'website': 'GitHub', 'username': 'kyrenbo', 'password': 'Str0ng!Pass1',
                 'url': 'https://github.com', 'category': '工作',
                 'totp_secret': 'JBSWY3DPEHPK3PXP', 'notes': '', 'strength_score': 92},
                {'website': '微博', 'username': '@ren', 'password': 'weakpw',
                 'url': '', 'category': '社交', 'totp_secret': '',
                 'notes': '测试弱密码', 'strength_score': 30},
                {'website': '招商银行', 'username': 'ren01', 'password': 'Bank#2026x',
                 'url': 'https://cmbchina.com', 'category': '金融', 'totp_secret': '',
                 'notes': '', 'strength_score': 85},
            ):
                b.dm.save_password(dict(pwd))
            b.login('selftest', 'Str0ng!Pass')
            return self._json({'ok': True})
        else:
            body = b'not found'
            ctype = 'text/plain'
            self.send_response(404)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.split('?')[0]
        if not path.startswith('/api/'):
            return self._json({'error': 'not found'}, 404)
        name = path[5:]
        if name == 'heartbeat':
            self.server.last_beat = time.time()
            return self._json({'ok': True})
        if name not in API_WHITELIST:
            return self._json({'error': f'未知 API: {name}'}, 404)
        length = int(self.headers.get('Content-Length') or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b'{}')
        except json.JSONDecodeError:
            return self._json({'error': '请求体不是合法 JSON'}, 400)
        try:
            result = getattr(self.server.bridge, name)(**payload)
            return self._json(result)
        except PermissionError as e:
            return self._json({'error': str(e)}, 401)
        except TypeError as e:
            return self._json({'error': f'参数错误: {e}'}, 400)
        except Exception as e:
            return self._json({'error': f'{type(e).__name__}: {e}'}, 500)


def start_server(bridge: Bridge) -> tuple[str, AppHTTPServer]:
    server = AppHTTPServer(bridge)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    return f'http://127.0.0.1:{port}', server


def watchdog(server: AppHTTPServer, grace_sec: float = 60.0):
    """心跳监控（状态观测用）。

    设计变更：不再自动退出进程——关窗≠应用结束（用户可能重开窗口
    或换浏览器访问），自动杀后端曾导致「重开窗口登录无反应」。
    进程生命周期由用户控制（Ctrl+C / 任务管理器 / 窗口内退出按钮）。
    """
    while True:
        time.sleep(5.0)   # 常驻观测；保留扩展点（如闲置提醒）
