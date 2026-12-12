"""Web UI 端到端测试夹具——真实本地服务 + 隔离数据目录 + 无头浏览器。

设计（诚实边界）：
- **隔离**：`Path.home()` 重定向到临时目录（DataManager 默认数据目录在 ~/.secretbook）——
  绝不读写真实密码库。旧 selftest.py 直接用真实数据目录，曾把已知密码的自测账户
  注册进用户的 users.json（本夹具从结构上杜绝同类事故）
- **剪贴板打桩**：pyperclip 换成内存 recorder——测试不读写系统剪贴板
- **无 Playwright 自动跳过**：单元测试矩阵（无浏览器）里整套用例 skip 而不是报错
- **真实链路**：真实 DataManager 加密落盘 + 真实 HTTP 服务 + 真实浏览器执行 app.js——
  测的是用户实际走的那条路，不是打桩的桥方法
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:   # 单元测试矩阵不装浏览器——整套 E2E 用例 skip
    expect = None
    sync_playwright = None

import webui.bridge as bridge_mod  # noqa: E402
from webui.server import start_server  # noqa: E402

# 测试账户（仅存在于临时数据目录）
ALICE = ('alice', 'Correct-Horse-2026!')
BOB = ('bob', 'Bob-Master-Pw-2026!')

# alice 的样本库：一条强密码带 TOTP、一条弱密码、一条普通
ALICE_ENTRIES = [
    {'website': 'GitHub', 'username': 'alice', 'password': 'Tr0ub4dor&3-xK9!pQw',
     'url': 'https://github.com', 'category': '工作', 'totp_secret': 'JBSWY3DPEHPK3PXP',
     'notes': ''},
    {'website': '微博', 'username': '@alice', 'password': 'weakpw', 'url': '',
     'category': '社交', 'totp_secret': '', 'notes': '弱密码样例'},
    {'website': '招商银行', 'username': 'alice01', 'password': 'Bank#2026x',
     'url': 'https://cmbchina.com', 'category': '金融', 'totp_secret': '', 'notes': ''},
]
BOB_ENTRIES = [
    {'website': 'Bob-Private-Bank', 'username': 'bob', 'password': 'Bob-Secret-Pw-99',
     'url': '', 'category': '', 'totp_secret': '', 'notes': 'bob 的私密备注'},
]
# carol：空密码库账户（空库引导 / 空态文案用例）
CAROL = ('carol', 'Carol-Master-Pw-2026!')


class FakeClipboard:
    """内存剪贴板：记录复制内容，不触碰系统剪贴板"""

    def __init__(self):
        self.current = ''
        self.history: list[str] = []

    def copy(self, text):
        self.current = text
        self.history.append(text)

    def paste(self):
        return self.current

    def expect(self, text, timeout=3.0):
        """等待复制落地（前端 fetch 异步，点击返回时剪贴板可能还没写）"""
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.current == text:
                return
            time.sleep(0.05)
        pytest.fail(f'剪贴板未出现预期内容（等待 {timeout}s）：'
                    f'实际 {self.current[:40]!r} ≠ 期望 {text[:40]!r}')


class WebUI:
    """页面对象：选择器集中在此（布局重构只改这里，用例不动）"""

    NAV = '.rail-item[data-nav="{}"]'

    def __init__(self, page, base_url):
        self.page = page
        self.base_url = base_url

    def open(self):
        self.page.goto(self.base_url + '/index.html')
        expect(self.page.locator('#view-login')).to_be_visible()

    def login(self, username=ALICE[0], password=ALICE[1]):
        self.page.fill('#login-user', username)
        self.page.fill('#login-pass', password)
        self.page.click('#login-btn')
        expect(self.page.locator('#view-main')).to_be_visible()

    def logout(self):
        self.page.click('#logout-btn')
        expect(self.page.locator('#view-login')).to_be_visible()

    def nav(self, name):
        self.page.click(self.NAV.format(name))

    def rows(self):
        return self.page.locator('#entry-list .entry-row')

    def select(self, index=0):
        self.rows().nth(index).click()

    def toast(self):
        return self.page.locator('#toast')

    def api(self, method, payload=None):
        """页面内直接 fetch API（模拟绕过 UI 的调用），返回 (status, json)"""
        return self.page.evaluate(
            """async ([method, payload]) => {
                const r = await fetch('/api/' + method, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(payload || {}),
                });
                return [r.status, await r.json().catch(() => ({}))];
            }""", [method, payload])

    def screenshot(self, name):
        """调试辅助：设 SB_E2E_SHOTS 目录即落盘截图"""
        import os
        shots = os.environ.get('SB_E2E_SHOTS')
        if shots:
            Path(shots).mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(Path(shots) / f'{name}.png'))


@pytest.fixture(scope='session')
def browser():
    if sync_playwright is None:
        pytest.skip('需要 Playwright（pip install playwright && playwright install chromium）')
    with sync_playwright() as p:
        yield p.chromium.launch(headless=True)


class _App:
    """一个测试用的完整应用实例：服务 + 桥 + 数据目录"""

    def __init__(self, bridge, server, base_url, tmp_home, clipboard):
        self.bridge = bridge
        self.server = server
        self.base_url = base_url
        self.tmp_home = tmp_home
        self.clipboard = clipboard


def _seed(bridge):
    """走真实 DataManager 注册账户并落盘样本数据"""
    dm = bridge.dm
    for (user, pw), entries in ((ALICE, ALICE_ENTRIES), (BOB, BOB_ENTRIES), (CAROL, [])):
        dm.register_user(user, pw)
        assert dm.login_user(user, pw)
        for entry in entries:
            ok, message, _dup = dm.save_password(dict(entry))
            assert ok, message


@pytest.fixture
def app(monkeypatch, browser):
    """每个用例一套全新应用：独立数据目录 + 独立端口 + 独立浏览器上下文"""
    tmp_home = tempfile.mkdtemp(prefix='sb-e2e-home-')
    clipboard = FakeClipboard()
    monkeypatch.setattr(bridge_mod, 'pyperclip', clipboard)
    with patch('pathlib.Path.home', return_value=Path(tmp_home)):
        bridge = bridge_mod.Bridge()
        base_url, server = start_server(bridge)
    try:
        _seed(bridge)
        context = browser.new_context(viewport={'width': 1180, 'height': 740},
                                      accept_downloads=True)
        page = context.new_page()
        yield _App(bridge, server, base_url, tmp_home, clipboard), WebUI(page, base_url)
    finally:
        context.close()
        # 取消 30s 自动清空计时器——否则夹具卸载后它会对真实剪贴板 paste()
        if bridge._clear_timer:
            bridge._clear_timer.cancel()
        server.shutdown()
        server.server_close()


@pytest.fixture
def ui(app):
    """已打开登录页的页面对象"""
    _a, ui = app
    ui.open()
    return ui


@pytest.fixture
def logged_in(ui):
    """已以 alice 登录的页面对象"""
    ui.login()
    expect(ui.rows()).to_have_count(len(ALICE_ENTRIES))
    return ui


@pytest.fixture
def clipboard(app):
    return app[0].clipboard


@pytest.fixture
def bridge(app):
    return app[0].bridge
