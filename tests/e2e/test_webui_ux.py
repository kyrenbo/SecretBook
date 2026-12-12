"""Web 体验对齐桌面版：空闲锁定 / 快捷键 / 主题记忆 / 后端生成器 / 验证码复制 / 弹窗关闭 / 列表键盘导航。"""
import re
import time

import pytest

from .conftest import ALICE, expect

pytestmark = pytest.mark.e2e

LIGHT = re.compile(r'\blight\b')
SELECTED = re.compile(r'\bsel\b')


def unlock(ui):
    ui.page.fill('#lock-pass', ALICE[1])
    ui.page.keyboard.press('Enter')
    expect(ui.page.locator('#lock-overlay')).to_be_hidden()


class TestIdleLock:
    """对齐桌面版：10 分钟没有任何操作就锁屏（此前 Web 版离开后一直敞着）"""

    def test_locks_after_ten_idle_minutes(self, logged_in):
        ui = logged_in
        # 不等真过 10 分钟：把「上次操作时间」拨回超时之前，再跑一次定期检查
        ui.page.evaluate('lastActivityAt = Date.now() - IDLE_LOCK_MS - 1; checkIdle();')
        expect(ui.page.locator('#lock-overlay')).to_be_visible()
        expect(ui.page.locator('#lock-user')).to_contain_text(ALICE[0])
        unlock(ui)
        ui.nav('logs')
        expect(ui.page.locator('#logs .log-row .ev', has_text='自动锁定')).to_have_count(1)

    def test_a_second_before_the_limit_does_not_lock(self, logged_in):
        ui = logged_in
        ui.page.evaluate('lastActivityAt = Date.now() - IDLE_LOCK_MS + 1000; checkIdle();')
        expect(ui.page.locator('#lock-overlay')).to_be_hidden()

    def test_any_activity_postpones_the_lock(self, logged_in):
        ui = logged_in
        ui.page.evaluate('lastActivityAt = Date.now() - IDLE_LOCK_MS - 1;')
        ui.page.keyboard.press('Shift')
        ui.page.evaluate('checkIdle();')
        expect(ui.page.locator('#lock-overlay')).to_be_hidden()

    def test_never_locks_the_login_page(self, ui):
        ui.page.evaluate('lastActivityAt = Date.now() - IDLE_LOCK_MS - 1; checkIdle();')
        expect(ui.page.locator('#lock-overlay')).to_be_hidden()
        expect(ui.page.locator('#view-login')).to_be_visible()


class TestCtrlL:
    """侧栏「锁屏」按钮上一直印着 Ctrl L，但此前并没有这个快捷键"""

    def test_ctrl_l_locks_and_only_the_master_password_unlocks(self, logged_in):
        ui = logged_in
        ui.page.keyboard.press('Control+l')
        expect(ui.page.locator('#lock-overlay')).to_be_visible()
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('#lock-overlay')).to_be_visible()
        unlock(ui)
        expect(ui.page.locator('#lock-overlay')).to_be_hidden()

    def test_ctrl_l_on_the_login_page_does_nothing(self, ui):
        ui.page.keyboard.press('Control+l')
        expect(ui.page.locator('#lock-overlay')).to_be_hidden()


class TestThemeMemory:
    def test_theme_choice_survives_a_reload(self, logged_in):
        ui = logged_in
        expect(ui.page.locator('body')).not_to_have_class(LIGHT)
        ui.page.click('#theme-toggle')
        expect(ui.page.locator('body')).to_have_class(LIGHT)
        ui.page.reload()
        expect(ui.page.locator('body')).to_have_class(LIGHT)
        expect(ui.page.locator('#theme-label')).to_have_text('深色主题')

    def test_default_stays_dark_until_the_user_chooses(self, ui):
        expect(ui.page.locator('body')).not_to_have_class(LIGHT)


class TestDismissals:
    """Esc 与点遮罩都能关掉弹窗"""

    def test_escape_closes_the_form_and_clears_the_password(self, logged_in):
        ui = logged_in
        ui.page.click('#add-btn')
        ui.page.fill('#f-password', 'Temporary-Pass-1')
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('#form-modal')).to_be_hidden()
        expect(ui.page.locator('#f-password')).to_have_value('')

    def test_clicking_the_backdrop_closes_the_form(self, logged_in):
        ui = logged_in
        ui.page.click('#add-btn')
        ui.page.mouse.click(4, 4)      # 遮罩的左上角，卡片之外
        expect(ui.page.locator('#form-modal')).to_be_hidden()

    def test_dragging_from_the_card_to_the_backdrop_keeps_it_open(self, logged_in):
        ui = logged_in
        ui.page.click('#add-btn')
        card = ui.page.locator('#form-modal .quick-card').bounding_box()
        ui.page.mouse.move(card['x'] + 30, card['y'] + 30)
        ui.page.mouse.down()
        ui.page.mouse.move(4, 4)
        ui.page.mouse.up()
        expect(ui.page.locator('#form-modal')).to_be_visible()

    def test_escape_closes_the_csv_export_dialog(self, logged_in):
        ui = logged_in
        ui.page.click('#csv-export-btn')
        expect(ui.page.locator('#csv-modal')).to_be_visible()
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('#csv-modal')).to_be_hidden()


class TestGeneratorAndStrength:
    """生成与强度评估都走后端，与列表里的分数是同一套实现"""

    def test_generator_uses_the_requested_length(self, logged_in):
        ui = logged_in
        ui.page.click('#add-btn')
        ui.page.fill('#f-gen-len', '24')
        ui.page.click('#f-gen')
        expect(ui.page.locator('#f-gen')).to_be_enabled()
        expect(ui.page.locator('#f-password')).to_have_value(re.compile(r'^.{24}$'))
        expect(ui.page.locator('#f-strength')).to_contain_text('强度：强 100')

    def test_generator_length_is_clamped(self, logged_in):
        ui = logged_in
        ui.page.click('#add-btn')
        ui.page.fill('#f-gen-len', '500')
        ui.page.click('#f-gen')
        expect(ui.page.locator('#f-gen-len')).to_have_value('64')
        expect(ui.page.locator('#f-password')).to_have_value(re.compile(r'^.{64}$'))

    def test_strength_line_agrees_with_the_list(self, logged_in):
        """旧的前端公式把 abc12345 算成「中 66」，存进去之后列表里却是最低分"""
        ui = logged_in
        ui.page.click('#add-btn')
        ui.page.fill('#f-password', 'abc12345')
        expect(ui.page.locator('#f-strength')).to_contain_text('强度：弱 0')
        ui.page.fill('#f-password', 'Tr0ub4dor&3-xK9!pQw')
        expect(ui.page.locator('#f-strength')).to_contain_text('强度：强 100')
        expect(ui.rows().nth(0).locator('.pill')).to_have_text('强 100')   # 同一条密码在列表里的分数

    def test_empty_password_shows_no_strength(self, logged_in):
        ui = logged_in
        ui.page.click('#add-btn')
        ui.page.fill('#f-password', 'abc12345')
        expect(ui.page.locator('#f-strength')).not_to_have_text('')
        ui.page.fill('#f-password', '')
        expect(ui.page.locator('#f-strength')).to_have_text('')


class TestListKeyboard:
    def test_arrow_keys_move_the_selection(self, logged_in):
        ui = logged_in
        rows = ui.rows()
        rows.nth(0).focus()
        ui.page.keyboard.press('ArrowDown')
        expect(rows.nth(1)).to_have_class(SELECTED)
        expect(ui.page.locator('.d-title')).to_have_text('微博')
        ui.page.keyboard.press('End')
        expect(rows.nth(2)).to_have_class(SELECTED)
        ui.page.keyboard.press('ArrowUp')
        expect(rows.nth(1)).to_have_class(SELECTED)
        ui.page.keyboard.press('Home')
        expect(rows.nth(0)).to_have_class(SELECTED)
        # 重绘会换掉全部行节点：键盘焦点要留在列表里，否则按一次方向键就断了
        expect(rows.nth(0)).to_be_focused()

    def test_enter_opens_the_focused_entry(self, logged_in):
        ui = logged_in
        ui.rows().nth(2).focus()
        ui.page.keyboard.press('Enter')
        expect(ui.page.locator('.d-title')).to_have_text('招商银行')


class TestTotpCopy:
    def test_clicking_the_code_copies_it(self, logged_in, clipboard):
        ui = logged_in
        ui.select(0)                      # GitHub：带两步验证
        code = ui.page.locator('#totp-code')
        expect(code).not_to_have_text('······')
        shown = code.inner_text()
        code.click()
        deadline = time.time() + 3
        while time.time() < deadline and not clipboard.current:
            time.sleep(0.02)
        # 验证码每 30 秒翻一次：复制到的可以是点击前或点击后显示的那一个
        assert clipboard.current in (shown, code.inner_text())
        expect(ui.toast()).to_have_text('验证码已复制')
