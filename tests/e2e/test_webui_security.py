"""Web UI 安全边界（端到端）——把复盘时实测确认过的攻击固化成回归用例。

- CSRF：第三方网页用 text/plain「简单请求」盲打写接口（修复前实测删掉了条目）
- 会话令牌：不带令牌的 API 调用一律 401；令牌读后即从地址栏抹掉
- CSP：脚本仅同源、禁内联事件——全流程不得出现策略违规
- demo_seed：正式模式不存在；自测模式才可用
"""
import pytest

from .conftest import ALICE, ALICE_ENTRIES, BOB, expect

pytestmark = pytest.mark.e2e

ATTACKER_HTML = """<!doctype html><html><body>evil page
<script>
(async () => {
  const tries = [];
  for (const [name, body] of [['delete_entry', {entry_id: ID}], ['list_passwords', {}]]) {
    try {
      const r = await fetch('http://127.0.0.1:PORT/api/' + name, {
        method: 'POST', mode: 'no-cors',
        headers: {'Content-Type': 'text/plain'}, body: JSON.stringify(body)});
      tries.push([name, r.status, r.type]);
    } catch (e) { tries.push([name, 'ERR', String(e)]); }
  }
  window.__attack = tries;
})();
</script></body></html>"""


class TestCsrf:
    def test_third_party_page_cannot_write_or_read_api(self, logged_in, app):
        """跨站页面发 no-cors 简单请求：写不进、读不到。"""
        a, _ui = app
        port = a.server.server_address[1]
        entry_id = next(p['id'] for p in a.bridge.dm.get_user_passwords()
                        if p['website'] == '招商银行')
        html = ATTACKER_HTML.replace('PORT', str(port)).replace('ID', str(entry_id))
        logged_in.page.context.route('http://evil.example/**',
            lambda route: route.fulfill(status=200, content_type='text/html', body=html))
        attacker = logged_in.page.context.new_page()
        attacker.goto('http://evil.example/attack.html')
        attacker.wait_for_function('window.__attack !== undefined', timeout=10000)
        result = attacker.evaluate('window.__attack')
        attacker.close()

        # no-cors 下响应是不透明的（status 0）——攻击者连「成没成功」都看不到
        assert [r[0] for r in result] == ['delete_entry', 'list_passwords']
        assert all(r[1] == 0 for r in result), result
        # 写接口确实没生效：条目还在
        assert any(p['id'] == entry_id for p in a.bridge.dm.get_user_passwords()), \
            '第三方网页删掉了密码条目'
        logged_in.page.reload()
        expect(logged_in.page.locator('#view-login')).to_be_visible()
        logged_in.login()
        expect(logged_in.rows()).to_have_count(len(ALICE_ENTRIES))


class TestToken:
    def test_api_calls_without_token_are_rejected(self, logged_in):
        status, body = logged_in.fetch_raw(
            'POST', '/api/list_passwords',
            headers={'Content-Type': 'application/json'}, body='{}')
        assert status == 401 and body['code'] == 'bad_token', (status, body)

    def test_token_is_scrubbed_from_address_bar(self, app):
        _a, ui = app
        ui.open()
        url = ui.page.url
        assert '#token=' not in url, f'令牌仍留在地址栏: {url}'
        # 刷新后仍可用（令牌在 sessionStorage）
        ui.page.reload()
        ui.login()
        expect(ui.rows()).to_have_count(len(ALICE_ENTRIES))

    def test_page_opened_without_token_explains_itself(self, app):
        """手工敲地址（没有 fragment）打开：给出可操作的提示，而不是莫名其妙的 401"""
        a, ui = app
        ui.page.goto(a.base_url + '/index.html')
        ui.page.fill('#login-user', ALICE[0])
        ui.page.fill('#login-pass', ALICE[1])
        ui.page.click('#login-btn')
        expect(ui.page.locator('#login-msg')).to_contain_text('会话令牌')
        expect(ui.page.locator('#view-main')).to_be_hidden()


class TestCsp:
    def test_no_csp_violations_across_core_flow(self, logged_in):
        logged_in.page.evaluate(
            "() => document.addEventListener('securitypolicyviolation',"
            " e => { window.__csp = window.__csp || [];"
            " window.__csp.push(e.violatedDirective + ' ' + e.blockedURI); })")
        logged_in.select(0)
        logged_in.page.click('#detail [data-toggle]')
        logged_in.nav('health')
        logged_in.page.locator('#dash .fix-row').first.click()
        logged_in.page.click('#add-btn')
        logged_in.page.click('#form-cancel')
        logged_in.nav('logs')
        logged_in.page.click('#csv-export-btn')
        logged_in.page.click('#csv-modal .btn.primary')
        expect(logged_in.page.locator('#csv-continue')).to_be_disabled()
        logged_in.page.click('#csv-modal .btn:not(.primary):not(.danger)')
        assert logged_in.page.evaluate('() => window.__csp || []') == []

    def test_no_inline_event_handlers_in_markup(self, logged_in):
        """CSP 下内联 onclick 不会执行——标记里一个都不能留"""
        for _ in range(3):
            logged_in.rows().nth(0).click()
        logged_in.nav('health')
        count = logged_in.page.evaluate(
            "() => document.querySelectorAll('[onclick], [onchange], [onload]').length")
        assert count == 0

    def test_csp_header_is_strict(self, app):
        _a, ui = app
        ui.open()
        csp = ui.page.evaluate(
            """async () => {
                const r = await fetch('/index.html');
                return [r.status, r.headers.get('Content-Security-Policy')];
            }""")
        assert csp[0] == 200
        assert "script-src 'self'" in csp[1]
        assert "frame-ancestors 'none'" in csp[1]
        assert "object-src 'none'" in csp[1]


class TestDemoSeed:
    def test_demo_param_is_inert_in_normal_mode(self, app):
        a, ui = app
        ui.page.goto(a.base_url + '/index.html?demo=1#token=' + a.server.token)
        ui.page.wait_for_timeout(1500)
        expect(ui.page.locator('#view-login')).to_be_visible()
        assert a.bridge._logged_in_user is None, '正式模式下 ?demo=1 不得自动登录'

    def test_selftest_mode_seeds_isolated_demo_data(self, make_app):
        a, ui = make_app(selftest=True)
        ui.page.goto(a.base_url + '/index.html?demo=1#token=' + a.server.token)
        expect(ui.page.locator('#view-main')).to_be_visible()
        expect(ui.rows()).to_have_count(3)
        assert a.bridge._logged_in_user == 'selftest'
        # 演示账户只落在隔离目录里
        assert (a.bridge.dm.data_dir / 'users.json').exists()
        assert str(a.bridge.dm.data_dir).startswith(a.tmp_home)


class TestLogsAndNotifications:
    def test_logs_page_shows_chinese_event_labels(self, logged_in):
        logged_in.nav('logs')
        rows = logged_in.page.locator('#logs .log-row')
        expect(rows.first).to_be_visible()
        labels = rows.locator('.ev').all_inner_texts()
        assert '登录成功' in labels, labels
        assert not any(lbl in ('undefined', '') or 'login_' in lbl for lbl in labels), labels

    def test_logs_are_isolated_per_account(self, app):
        """bob 看不到 alice 的安全事件"""
        _a, ui = app
        ui.open()
        ui.login(*ALICE)
        ui.nav('logs')
        expect(ui.page.locator('#logs')).to_contain_text(ALICE[0])
        ui.logout()
        ui.login(*BOB)
        ui.nav('logs')
        text = ui.page.locator('#logs').inner_text()
        assert ALICE[0] not in text, text
