"""Web UI 本地服务的安全边界（HTTP 级，纯标准库）。

背景：复盘时在真实服务上实测确认了四个问题——
1. 伪造 Host 头（DNS rebinding 同构）可读全部条目
2. 第三方网页用 text/plain「简单请求」可盲打写接口（实测删掉了条目）
3. GET /api/demo_seed 无条件开放：一个请求即免密登录，并把已知密码的账户注册进真实密码库
4. 未登录即可读安全日志

本文件把这些攻击逐条固化为回归用例。
"""
import http.client
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'webui'))

import webui.bridge as bridge_mod
from webui.server import API_WHITELIST, AUTH_HEADER, CSP, MAX_BODY_BYTES, start_server

USER, PASSWORD = 'tester', 'master-pw'


class FakeDataManager:
    """最小打桩：只提供登录判定与一份固定数据（服务层测试不关心加密）"""

    def __init__(self, data_dir=None):   # 与真 DataManager 同签名（Bridge(data_dir=…））
        self.current_user = None
        self.encryption_key = None

    def login_user(self, username, password):
        self.current_user = username
        return password == PASSWORD

    def get_user_passwords(self):
        return [{'id': 1, 'website': 'github.com', 'username': 'a', 'password': 'S3cret-Pw',
                 'totp_secret': '', 'url': '', 'notes': '', 'category': '',
                 'updated_at': '2026-12-01', 'created_at': '2026-12-01'}]


class Client:
    """裸 HTTP 客户端：能伪造任意头（urllib 会自作主张改写 Host，所以直接用 http.client）"""

    def __init__(self, server):
        self.server = server
        self.port = server.server_address[1]

    def request(self, method, path, headers=None, body=None, host=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        hdrs = dict(headers or {})
        payload = body
        if payload is None and method == 'POST':
            payload = b'{}'
        if payload is not None and 'Content-Length' not in hdrs:
            hdrs['Content-Length'] = str(len(payload))
        conn.putrequest(method, path, skip_host=bool(host), skip_accept_encoding=True)
        for k, v in hdrs.items():
            conn.putheader(k, v)
        if host is not None:
            conn.putheader('Host', host)
        conn.endheaders(payload)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw
        return resp.status, dict(resp.getheaders()), data

    def api(self, name, payload=None, headers=None, body=None, **extra):
        """带合法令牌调 API（headers 可覆盖令牌伪造攻击）；默认请求体是 JSON 对象"""
        hdrs = {AUTH_HEADER: self.server.token, 'Content-Type': 'application/json'}
        hdrs.update(headers or {})
        if body is None:
            body = json.dumps(payload if payload is not None else {}).encode()
        return self.request('POST', f'/api/{name}', headers=hdrs, body=body, **extra)


@pytest.fixture
def stack(monkeypatch):
    """已登录的桥 + 真实服务（随机端口）"""
    monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
    bridge = bridge_mod.Bridge()
    bridge._logged_in_user = USER
    _base, server = start_server(bridge)
    try:
        yield bridge, server, Client(server)
    finally:
        server.shutdown()
        server.server_close()


class TestToken:
    def test_api_without_token_rejected(self, stack):
        _b, _s, c = stack
        status, _h, body = c.request('POST', '/api/list_passwords',
                                     headers={'Content-Type': 'application/json'})
        assert status == 401 and body['code'] == 'bad_token', (status, body)

    def test_api_with_wrong_token_rejected(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.api('list_passwords', headers={AUTH_HEADER: 'forged'})
        assert status == 401

    def test_api_with_valid_token_works(self, stack):
        _b, _s, c = stack
        status, _h, body = c.api('list_passwords')
        assert status == 200 and body['total'] == 1

    def test_token_is_random_per_launch(self, monkeypatch):
        monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
        tokens = set()
        for _ in range(3):
            _base, server = start_server(bridge_mod.Bridge())
            tokens.add(server.token)
            server.shutdown()
            server.server_close()
        assert len(tokens) == 3, '每次启动必须是不同的令牌'
        assert all(len(t) >= 40 for t in tokens)

    def test_heartbeat_requires_token(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.request('POST', '/api/heartbeat')
        assert status == 401

    def test_non_ascii_token_header_rejected(self, stack):
        """令牌头带非 ASCII 字符（latin-1 可编码）必须判否，不能抛异常变 500"""
        _b, _s, c = stack
        status, _h, _body = c.api('list_passwords', headers={AUTH_HEADER: 'tökén-forged'})
        assert status == 401


class TestHostAndOrigin:
    def test_forged_host_rejected(self, stack):
        """DNS rebinding：页面源是 evil.example.com 但解析到 127.0.0.1——Host 头会暴露它"""
        _b, server, c = stack
        status, _h, body = c.api('list_passwords',
                                 host=f'evil.example.com:{server.server_address[1]}')
        assert status == 403, (status, body)
        assert 'password' not in json.dumps(body)

    def test_localhost_host_allowed(self, stack):
        _b, server, c = stack
        status, _h, _body = c.api('lock_status',
                                  host=f'localhost:{server.server_address[1]}')
        assert status == 200

    def test_cross_origin_rejected(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.api('delete_entry', {'entry_id': 1},
                                  headers={'Origin': 'http://evil.example.com'})
        assert status == 403

    def test_same_origin_allowed(self, stack):
        _b, server, c = stack
        status, _h, _body = c.api('lock_status',
                                  headers={'Origin': f'http://127.0.0.1:{server.server_address[1]}'})
        assert status == 200

    def test_static_routes_reject_forged_host(self, stack):
        _b, server, c = stack
        status, _h, _body = c.request('GET', '/', host=f'evil.example.com:{server.server_address[1]}')
        assert status == 403


class TestBodyRules:
    def test_text_plain_csrf_request_rejected(self, stack):
        """跨站「简单请求」用的就是 text/plain——此前服务端照单全收"""
        _b, _s, c = stack
        status, _h, body = c.request(
            'POST', '/api/delete_entry',
            headers={AUTH_HEADER: _s.token, 'Content-Type': 'text/plain'},
            body=json.dumps({'entry_id': 1}).encode())
        assert status == 415, (status, body)

    def test_oversized_body_rejected_without_reading(self, stack):
        """按声明的 Content-Length 拒绝——真把 1MB+ 读进来再判就晚了"""
        _b, _s, c = stack
        status, _h, _body = c.api(
            'add_entry', headers={'Content-Length': str(MAX_BODY_BYTES + 1)}, body=b'{}')
        assert status == 413

    def test_non_json_body_rejected(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.api('login', body=b'not json')
        assert status == 400

    def test_non_object_json_rejected(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.api('login', body=b'[1, 2]')
        assert status == 400

    def test_unknown_api_rejected(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.api('not_a_method')
        assert status == 404

    def test_whitelist_does_not_expose_internals(self):
        """白名单里绝不能出现 call / drain_notifications / seed_demo / 下划线方法"""
        for name in ('call', 'drain_notifications', 'seed_demo', 'call', 'demo_seed'):
            assert name not in API_WHITELIST, name
        assert all(not n.startswith('_') for n in API_WHITELIST)


class TestSecurityHeaders:
    @pytest.mark.parametrize('path', ['/', '/index.html', '/app.css', '/app.js'])
    def test_static_responses_have_security_headers(self, stack, path):
        _b, _s, c = stack
        status, headers, body = c.request('GET', path)
        assert status == 200 and isinstance(body, bytes)
        lowered = {k.lower(): v for k, v in headers.items()}
        assert lowered['x-content-type-options'] == 'nosniff'
        assert lowered['x-frame-options'] == 'DENY'
        assert lowered['referrer-policy'] == 'no-referrer'
        assert lowered['content-security-policy'] == CSP
        assert lowered['cache-control'] == 'no-store'
        assert "script-src 'self'" in CSP and 'unsafe-inline' not in CSP.split(';')[1]

    def test_api_responses_have_security_headers(self, stack):
        _b, _s, c = stack
        _status, headers, _body = c.api('lock_status')
        lowered = {k.lower(): v for k, v in headers.items()}
        assert lowered['x-content-type-options'] == 'nosniff'
        assert lowered['content-security-policy'] == CSP

    def test_server_header_hides_python_version(self, stack):
        _b, _s, c = stack
        _status, headers, _body = c.request('GET', '/')
        lowered = {k.lower(): v for k, v in headers.items()}
        assert 'python' not in lowered['server'].lower()
        assert lowered['server'] == 'SecretBook'

    def test_unknown_path_404(self, stack):
        _b, _s, c = stack
        status, _h, _body = c.request('GET', '/static/../webui/bridge.py')
        assert status == 404
        status, _h, _body = c.request('GET', '/webui/bridge.py')
        assert status == 404


class TestDemoSeedBackdoor:
    def test_demo_seed_absent_in_normal_mode(self, stack):
        """正式模式：接口不存在（404），不登录、不建账户"""
        bridge, _s, c = stack
        bridge._logged_in_user = None
        status, _h, body = c.request('GET', '/api/demo_seed', headers={AUTH_HEADER: _s.token})
        assert status == 404, (status, body)
        assert bridge._logged_in_user is None

    def test_demo_seed_requires_token_in_selftest_mode(self, tmp_path):
        bridge = bridge_mod.Bridge(str(tmp_path / 'vault'))
        _base, server = start_server(bridge, selftest=True)
        try:
            status, _h, _body = Client(server).request('GET', '/api/demo_seed')
            assert status == 401
        finally:
            server.shutdown()
            server.server_close()

    def test_demo_seed_only_touches_isolated_data_dir(self, tmp_path):
        """自测模式的演示账户只能落在显式给的隔离目录里"""
        vault = tmp_path / 'vault'
        bridge = bridge_mod.Bridge(str(vault))
        _base, server = start_server(bridge, selftest=True)
        try:
            c = Client(server)
            assert server.app_url('?demo=1').endswith('#token=' + server.token)
            status, _h, body = c.request('GET', '/api/demo_seed',
                                         headers={AUTH_HEADER: server.token})
            assert status == 200 and body['ok'] is True
            assert bridge._logged_in_user == 'selftest'
            assert (vault / 'users.json').exists()
            assert 'selftest' in (vault / 'users.json').read_text(encoding='utf-8')
        finally:
            server.shutdown()
            server.server_close()
