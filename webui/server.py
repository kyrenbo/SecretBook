"""本地应用服务：静态前端 + JSON API + 心跳。

安全边界——「本地服务」不等于「只有本应用能访问」：同机任意进程、浏览器里的任意网页，
都能对 127.0.0.1 发请求。密码管理器的本地 API 必须假设调用方可能是恶意的：

- 仅绑定 127.0.0.1 随机端口，无网络暴露；端口独占（Windows 上不设 SO_REUSEADDR，
  避免被同机进程抢占同一端口）
- **每次启动随机会话令牌**：所有 /api 请求必须带 `X-SecretBook-Token` 请求头。令牌经
  URL fragment 交给前端（`#token=…`；fragment 不进请求行、不进 Referer），前端读到后
  立即从地址栏抹掉并存 sessionStorage。跨站页面发不出自定义请求头（会触发 CORS 预检，
  而本服务从不回放行头）——CSRF 打不到、DNS rebinding 读不到
- **Host / Origin 校验**：Host 必须是 `127.0.0.1:{port}` 或 `localhost:{port}`；
  带 Origin 的请求必须同源
- POST 强制 `application/json`（跨站「简单请求」也过不了）+ 请求体上限 1 MiB
- 安全响应头：nosniff / 禁止内嵌 / 不发 Referer / CSP（脚本仅同源，禁内联脚本）
- `/api/<method>` → Bridge 白名单方法（JSON 进出），经 `Bridge.call` 串行执行
- 前端每 3s 心跳；心跳响应捎带后端待推送提示（如「剪贴板中的密码已自动清除」）

诚实边界：不防御**同用户权限**的本地进程——它能从进程命令行拿到令牌，也能直接读本
进程内存里的解密数据；那需要操作系统级隔离，不是应用层能解决的。
"""
from __future__ import annotations

import json
import secrets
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
    'generate_password', 'evaluate_strength',
)

# 会话令牌请求头（名字不带 token：bandit 规则会把它误判成硬编码密钥）
AUTH_HEADER = 'X-SecretBook-Token'
MAX_BODY_BYTES = 1024 * 1024
_STATIC_ROUTES = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/index.html': ('index.html', 'text/html; charset=utf-8'),
    '/app.css': ('app.css', 'text/css; charset=utf-8'),
    '/app.js': ('app.js', 'application/javascript; charset=utf-8'),
}
# 脚本仅允许同源外部文件（禁内联脚本与内联事件处理器）；样式表同源，style 属性需 unsafe-inline
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
       "form-action 'none'; frame-ancestors 'none'")


class AppHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False   # 不设 SO_REUSEADDR：Windows 上它允许同机进程绑同一端口

    def __init__(self, bridge: Bridge, selftest: bool = False):
        self.bridge = bridge
        self.selftest = selftest        # 仅 --selftest 模式开放 /api/demo_seed
        self.last_beat: float | None = None
        super().__init__(('127.0.0.1', 0), _Handler)
        port = self.server_address[1]
        self.token = secrets.token_urlsafe(32)
        self.allowed_hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        self.allowed_origins = {f'http://127.0.0.1:{port}', f'http://localhost:{port}'}

    @property
    def base_url(self) -> str:
        return f'http://127.0.0.1:{self.server_address[1]}'

    def app_url(self, query: str = '') -> str:
        """带会话令牌的前端入口。令牌走 URL fragment——不进请求行，也不会随 Referer 外泄。"""
        return f'{self.base_url}/index.html{query}#token={self.token}'


class _Handler(BaseHTTPRequestHandler):
    server: AppHTTPServer
    timeout = 15   # 连接读超时：慢速 / 挂起的连接不能长期占住处理线程

    def version_string(self) -> str:
        return 'SecretBook'   # 不回显 Python 版本

    def log_message(self, fmt, *args):
        pass

    # ---------- 请求准入 ----------

    def _origin_allowed(self) -> str:
        """Host / Origin 校验；不允许时返回原因。"""
        if self.headers.get('Host', '') not in self.server.allowed_hosts:
            return 'Host 不被允许'
        origin = self.headers.get('Origin')
        if origin and origin not in self.server.allowed_origins:
            return 'Origin 不被允许'
        return ''

    def _token_ok(self) -> bool:
        given = self.headers.get(AUTH_HEADER, '')
        try:
            return secrets.compare_digest(given.encode(), self.server.token.encode())
        except UnicodeEncodeError:   # 非ASCII头：直接判否
            return False

    def _content_length(self) -> int | None:
        """Content-Length；缺失按 0，非法返回 None。"""
        raw = self.headers.get('Content-Length')
        if raw is None:
            return 0
        try:
            return max(0, int(raw))
        except ValueError:
            return None

    def _drain(self):
        """回错误响应前把请求体读掉（上限 MAX_BODY_BYTES）。

        连接上留着未读数据就关闭会触发 RST——客户端收不到我们精心准备的 401 / 403 / 415，
        只看到一个网络错误（浏览器里是 Failed to fetch）。
        """
        length = self._content_length()
        # 成功路径已读过的部分不再读（否则会阻塞到连接超时）
        budget = MAX_BODY_BYTES if length is None else min(length, MAX_BODY_BYTES)
        remaining = budget - self._body_read
        try:
            # 谎报 Content-Length 的客户端（声明比实际发得多）最多拖住这个线程 2 秒
            self.connection.settimeout(2.0)
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                self._body_read += len(chunk)
                remaining -= len(chunk)
        except OSError:
            pass   # 超时 / 连接被重置：能读多少算多少
        finally:
            self.connection.settimeout(self.timeout)

    # ---------- 响应 ----------

    def _security_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', CSP)

    def _send(self, body: bytes, ctype: str, status: int = 200):
        self.send_response(status)
        self._security_headers()
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status: int = 200):
        self._send(json.dumps(obj, ensure_ascii=False).encode('utf-8'),
                   'application/json; charset=utf-8', status)

    def _bad_token(self):
        self._json({'error': '会话令牌无效或缺失', 'code': 'bad_token'}, 401)

    # ---------- 路由 ----------

    def do_GET(self):
        path = self.path.split('?')[0]
        why = self._origin_allowed()
        if why:
            return self._json({'error': why}, 403)
        if path in _STATIC_ROUTES:
            name, ctype = _STATIC_ROUTES[path]
            try:
                body = (_STATIC / name).read_bytes()
            except OSError as e:
                return self._json({'error': f'静态资源不可用: {e}'}, 500)
            return self._send(body, ctype)
        if path == '/api/demo_seed':
            return self._demo_seed()
        self._json({'error': 'not found'}, 404)

    def _demo_seed(self):
        """视觉验收后门：注册自测账户 + 样本数据并登录。仅 --selftest 模式（数据目录已隔离）可用。

        此前它无条件开放在生产服务上：任何本地进程、乃至浏览器里的任意网页发一个 GET，
        就能让会话变成 selftest，并把密码明文写在源码里的账户注册进用户的真实密码库。
        """
        if not self.server.selftest:
            return self._json({'error': 'not found'}, 404)
        if not self._token_ok():
            return self._bad_token()
        self.server.bridge.seed_demo()
        self._json({'ok': True})

    def do_POST(self):
        self._body_read = 0
        status, body = self._handle_post()
        # 错误响应没读过请求体——先读掉再回，否则客户端收到的是 RST 而不是这个状态码
        self._drain()
        self._json(body, status)

    def _handle_post(self) -> tuple[int, dict]:
        """处理 POST，返回 (status, body)。"""
        path = self.path.split('?')[0]
        why = self._origin_allowed()
        if why:
            return 403, {'error': why}
        if not path.startswith('/api/'):
            return 404, {'error': 'not found'}
        if not self._token_ok():
            return 401, {'error': '会话令牌无效或缺失', 'code': 'bad_token'}
        name = path[5:]
        if name == 'heartbeat':
            self.server.last_beat = time.time()
            return 200, {'ok': True,
                         'notifications': self.server.bridge.drain_notifications()}
        if name not in API_WHITELIST:
            return 404, {'error': f'未知 API: {name}'}
        ctype = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        if ctype != 'application/json':
            return 415, {'error': '请求体必须是 application/json'}
        length = self._content_length()
        if length is None:
            return 400, {'error': 'Content-Length 非法'}
        if length > MAX_BODY_BYTES:
            return 413, {'error': '请求体过大'}
        try:
            raw = self.rfile.read(length) if length else b'{}'
            self._body_read = len(raw)
            payload = json.loads(raw or b'{}')
        except (json.JSONDecodeError, UnicodeDecodeError):
            return 400, {'error': '请求体不是合法 JSON'}
        if not isinstance(payload, dict):
            return 400, {'error': '请求体必须是 JSON 对象'}
        try:
            return 200, self.server.bridge.call(name, **payload)
        except PermissionError as e:
            return 401, {'error': str(e)}
        except TypeError as e:
            return 400, {'error': f'参数错误: {e}'}
        except Exception as e:   # 未预期异常：回类型与消息便于排查（本地单用户应用）
            return 500, {'error': f'{type(e).__name__}: {e}'}


def start_server(bridge: Bridge, selftest: bool = False) -> tuple[str, AppHTTPServer]:
    server = AppHTTPServer(bridge, selftest=selftest)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    return server.base_url, server


def watchdog(server: AppHTTPServer, grace_sec: float = 60.0):
    """心跳监控（状态观测用）。

    设计变更：不再自动退出进程——关窗≠应用结束（用户可能重开窗口
    或换浏览器访问），自动杀后端曾导致「重开窗口登录无反应」。
    进程生命周期由用户控制（Ctrl+C / 任务管理器 / 窗口内退出按钮）。
    """
    while True:
        time.sleep(5.0)   # 常驻观测；保留扩展点（如闲置提醒）
