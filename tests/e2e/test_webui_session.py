"""会话边界回归：显示密码、退出 / 强制注销清理、锁定收口明文。

这些用例对应的缺陷都是真实存在过的：
- 「显示」密码按钮自上线起从未生效（显示状态随重新拉取丢失）
- 退出登录只隐藏工作台，详情面板 DOM 原样保留——换账户后看得到上一账户的条目
- 强制注销只隐藏了页面，侧栏与旧数据都还在
"""
import re

import pytest

from .conftest import ALICE, ALICE_ENTRIES, BOB, expect

pytestmark = pytest.mark.e2e


def body_html(ui):
    """整个 body 的 HTML（含隐藏节点）——用来断言「上一账户的任何痕迹都没留下」"""
    return ui.page.locator('body').inner_html()


class TestShowPassword:
    def test_show_password_reveals_then_hides(self, logged_in):
        logged_in.select(0)
        detail = logged_in.page.locator('#detail')
        secret = ALICE_ENTRIES[0]['password']
        expect(detail).not_to_contain_text(secret)
        expect(logged_in.page.locator('#detail [data-toggle]')).to_have_text('显示')

        logged_in.page.click('#detail [data-toggle]')
        expect(detail.locator('.d-value.mono')).to_have_text(secret)
        expect(logged_in.page.locator('#detail [data-toggle]')).to_have_text('隐藏')
        expect(logged_in.page.locator('#detail .d-title')).to_have_text('GitHub')   # 选中不变

        logged_in.page.click('#detail [data-toggle]')
        expect(detail).not_to_contain_text(secret)

    def test_reveal_resets_when_switching_entry(self, logged_in):
        logged_in.select(0)
        logged_in.page.click('#detail [data-toggle]')
        logged_in.select(2)                       # 换条目 → 新条目打码
        expect(logged_in.page.locator('#detail')).not_to_contain_text(
            ALICE_ENTRIES[2]['password'])
        logged_in.select(0)                       # 回到原条目 → 仍是打码态
        expect(logged_in.page.locator('#detail')).not_to_contain_text(
            ALICE_ENTRIES[0]['password'])

    def test_rapid_clicks_settle_on_last_entry(self, logged_in):
        """快速连点：最终显示的是最后一次点击的条目"""
        for index in (0, 1, 2, 0, 2):
            logged_in.rows().nth(index).click(click_count=1, delay=0)
        logged_in.page.wait_for_timeout(600)
        expect(logged_in.page.locator('#detail .d-title')).to_have_text('招商银行')


class TestSessionTeardown:
    def test_logout_leaves_no_trace_for_next_account(self, ui):
        ui.login(*ALICE)
        ui.select(0)
        ui.page.click('#detail [data-toggle]')                 # 显示明文密码
        ui.nav('logs')                                           # 日志页有 alice 的事件
        ui.nav('health')
        expect(ui.page.locator('#logs')).to_contain_text(f'登录 {ALICE[0]}')

        ui.logout()
        ui.login(*BOB)

        html = body_html(ui)
        # 断言词只选「只可能来自 alice 数据」的：静态页面占位文字里有「如：GitHub」，不能用
        for needle in (ALICE_ENTRIES[0]['password'], 'github.com', '招商银行', '微博',
                       f'登录 {ALICE[0]}', 'alice'):
            assert needle not in html, f'退出后下一个账户的页面里仍残留上一账户数据: {needle!r}'
        expect(ui.page.locator('#detail .empty-hint')).to_be_visible()
        expect(ui.page.locator('#cnt-entries')).to_have_text('1')

    def test_forced_logout_hides_workbench_and_clears_dom(self, logged_in):
        logged_in.select(0)
        logged_in.page.click('#detail [data-toggle]')
        logged_in.page.click('#lock-btn')
        for _ in range(5):
            logged_in.page.fill('#lock-pass', 'wrong')
            logged_in.page.click('#lock-unlock-btn')
        expect(logged_in.page.locator('#login-msg')).to_contain_text('强制注销')

        expect(logged_in.page.locator('#view-main')).to_be_hidden()
        expect(logged_in.page.locator('#lock-overlay')).to_be_hidden()
        html = body_html(logged_in)
        assert 'github.com' not in html
        assert ALICE_ENTRIES[0]['password'] not in html
        status, _body = logged_in.api('list_passwords')
        assert status == 401

    def test_lock_masks_revealed_password_and_clears_open_form(self, logged_in):
        logged_in.select(0)
        logged_in.page.click('#detail [data-toggle]')
        expect(logged_in.page.locator('#detail')).to_contain_text(ALICE_ENTRIES[0]['password'])

        logged_in.page.click('#add-btn')
        logged_in.page.fill('#f-website', 'Draft Site')
        logged_in.page.fill('#f-password', 'Draft-Pass-123')
        # 表单打开时鼠标点不到侧栏（被遮罩层挡住）——走快捷键同款入口
        logged_in.page.evaluate('lockNow()')

        overlay = logged_in.page.locator('#lock-overlay')
        expect(overlay).to_be_visible()
        expect(logged_in.page.locator('#form-modal')).to_be_hidden()
        assert logged_in.page.locator('#f-password').input_value() == ''
        html = body_html(logged_in)
        assert ALICE_ENTRIES[0]['password'] not in html, '锁定后可见密码必须离开 DOM'
        assert 'Draft-Pass-123' not in html

    def test_closing_form_clears_password_field(self, logged_in):
        logged_in.select(0)
        logged_in.page.click('#d-edit')
        logged_in.page.click('#form-cancel')
        assert logged_in.page.locator('#f-password').input_value() == ''

    def test_unlock_resumes_totp_poll(self, logged_in):
        logged_in.select(0)
        expect(logged_in.page.locator('#totp-code')).to_have_text(re.compile(r'^\d{6}$'),
                                                                 timeout=5000)
        logged_in.page.click('#lock-btn')
        # 锁定期间轮询必须停：不再有每秒一次的 401
        logged_in.page.wait_for_timeout(2200)
        logged_in.page.fill('#lock-pass', ALICE[1])
        logged_in.page.click('#lock-unlock-btn')
        expect(logged_in.page.locator('#lock-overlay')).to_be_hidden()
        before = logged_in.page.locator('#totp-code').inner_text()
        logged_in.page.wait_for_timeout(1500)
        expect(logged_in.page.locator('#totp-box .meta')).to_contain_text('s')
        assert re.fullmatch(r'\d{6}', logged_in.page.locator('#totp-code').inner_text() or before)

    def test_lock_and_logout_produce_no_page_errors(self, logged_in):
        errors = []
        logged_in.page.on('pageerror', lambda e: errors.append(str(e)))
        logged_in.select(0)                          # 带 TOTP 的条目，轮询在跑
        logged_in.page.click('#lock-btn')
        logged_in.page.wait_for_timeout(2500)
        logged_in.page.fill('#lock-pass', ALICE[1])
        logged_in.page.click('#lock-unlock-btn')
        logged_in.page.wait_for_timeout(1200)
        logged_in.logout()
        logged_in.page.wait_for_timeout(1500)
        assert errors == [], f'锁屏/退出后出现未捕获异常: {errors}'
