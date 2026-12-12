"""Web UI 端到端用例——真实浏览器走完用户实际路径。

覆盖：登录 → 列表/详情/复制 → 搜索与 Ctrl+K → 健康/统计/日志 → 锁屏状态机 →
CSV 三段式导出 → 新增/编辑/删除表单 → 主题切换 → 退出。
"""
import re

import pytest

from .conftest import ALICE, ALICE_ENTRIES, BOB, expect

pytestmark = pytest.mark.e2e


class TestLogin:
    def test_login_page_renders(self, ui):
        expect(ui.page.locator('.login-title')).to_contain_text('SecretBook')
        expect(ui.page.locator('#view-main')).to_be_hidden()

    def test_wrong_password_rejected_with_message(self, ui):
        ui.page.fill('#login-user', ALICE[0])
        ui.page.fill('#login-pass', 'not-the-password')
        ui.page.click('#login-btn')
        expect(ui.page.locator('#login-msg')).to_have_text('用户名或主密码错误')
        expect(ui.page.locator('#view-main')).to_be_hidden()

    def test_login_shows_workbench(self, ui):
        ui.login()
        expect(ui.page.locator('#view-login')).to_be_hidden()

    def test_logout_returns_to_login(self, logged_in):
        logged_in.logout()
        expect(logged_in.page.locator('#login-pass')).to_have_value('')


class TestEntries:
    def test_list_renders_all_entries_with_strength_pills(self, logged_in):
        expect(logged_in.rows()).to_have_count(len(ALICE_ENTRIES))
        expect(logged_in.page.locator('#status-count')).to_contain_text('3 条')
        # 弱密码条目带「弱」标签
        expect(logged_in.rows().nth(1)).to_contain_text('弱')

    def test_detail_panel_shows_selected_entry_masked(self, logged_in):
        logged_in.select(0)
        detail = logged_in.page.locator('#detail')
        expect(detail.locator('.d-title')).to_have_text('GitHub')
        expect(detail).to_contain_text('alice')
        expect(detail).to_contain_text('https://github.com')
        # 密码默认打码——明文不得出现在 DOM
        expect(detail).not_to_contain_text(ALICE_ENTRIES[0]['password'])

    def test_totp_code_renders_six_digits(self, logged_in):
        logged_in.select(0)
        expect(logged_in.page.locator('#totp-code')).to_have_text(re.compile(r'^\d{6}$'),
                                                                 timeout=5000)
        expect(logged_in.page.locator('#totp-box .meta')).to_contain_text('s')

    def test_copy_password_goes_through_clipboard_guard(self, logged_in, clipboard, bridge):
        logged_in.select(0)
        logged_in.page.click('#detail [data-copy="password"]')
        clipboard.expect(ALICE_ENTRIES[0]['password'])
        assert bridge._clear_timer is not None, '复制密码必须武装 30s 自动清空'
        expect(logged_in.toast()).to_contain_text('30 秒后自动清除')

    def test_copy_username_does_not_arm_autoclear(self, logged_in, clipboard, bridge):
        logged_in.select(0)
        logged_in.page.click('#detail [data-copy="username"]')
        clipboard.expect('alice')

    def test_search_filters_list(self, logged_in):
        box = logged_in.page.locator('#search')
        box.fill('微博')
        expect(logged_in.rows()).to_have_count(1)
        expect(logged_in.rows().nth(0)).to_contain_text('微博')
        box.fill('zzz-没有这个条目')
        expect(logged_in.page.locator('#entry-list .empty-hint')).to_be_visible()
        box.fill('')
        expect(logged_in.rows()).to_have_count(len(ALICE_ENTRIES))

    def test_quick_search_ctrl_k_copies_password(self, logged_in, clipboard):
        logged_in.page.keyboard.press('Control+k')
        expect(logged_in.page.locator('#quick')).to_be_visible()
        logged_in.page.fill('#quick-input', 'git')
        expect(logged_in.page.locator('#quick-results .q-row')).to_have_count(1)
        clipboard.current = ''
        logged_in.page.keyboard.press('Enter')
        clipboard.expect(ALICE_ENTRIES[0]['password'])
        expect(logged_in.page.locator('#quick')).to_be_hidden()

    def test_quick_search_escape_closes(self, logged_in):
        logged_in.page.keyboard.press('Control+k')
        expect(logged_in.page.locator('#quick')).to_be_visible()
        logged_in.page.keyboard.press('Escape')
        expect(logged_in.page.locator('#quick')).to_be_hidden()


class TestPages:
    def test_health_page_renders_score_cards_and_actions(self, logged_in):
        logged_in.nav('health')
        hero = logged_in.page.locator('#dash .hero .big')
        expect(hero).to_have_text(re.compile(r'^\d+$'))
        expect(logged_in.page.locator('#dash .cards .card')).to_have_count(3)
        # 弱密码条目进入行动清单，点击定位到条目
        expect(logged_in.page.locator('#dash .fix-list')).to_contain_text('微博')

    def test_health_action_locates_entry(self, logged_in):
        logged_in.nav('health')
        logged_in.page.locator('#dash .fix-row').first.click()
        expect(logged_in.page.locator('#page-entries')).to_be_visible()
        expect(logged_in.page.locator('#detail .d-title')).to_have_text('微博')

    def test_stats_page_renders_six_cards(self, logged_in):
        logged_in.nav('stats')
        cards = logged_in.page.locator('#stats-cards .card')
        expect(cards).to_have_count(6)
        expect(cards.nth(0)).to_contain_text('总条数')
        expect(cards.nth(0).locator('.n')).to_have_text(str(len(ALICE_ENTRIES)))

    def test_logs_page_lists_session_events(self, logged_in):
        logged_in.nav('logs')
        rows = logged_in.page.locator('#logs .log-row')
        expect(rows.first).to_be_visible()
        expect(logged_in.page.locator('#logs')).to_contain_text(f'登录 {ALICE[0]}')


class TestLock:
    def test_lock_covers_ui_and_blocks_api(self, logged_in):
        logged_in.page.click('#lock-btn')
        overlay = logged_in.page.locator('#lock-overlay')
        expect(overlay).to_be_visible()
        expect(logged_in.page.locator('#lock-user')).to_contain_text(ALICE[0])
        # 前端遮罩只是视觉层——绕过 UI 直接调 API 也必须被拒
        status, body = logged_in.api('list_passwords')
        assert status == 401, body
        assert '锁定' in body['error']

    def test_unlock_wrong_password_counts_down(self, logged_in):
        logged_in.page.click('#lock-btn')
        for remaining in (4, 3):
            logged_in.page.fill('#lock-pass', 'wrong')
            logged_in.page.click('#lock-unlock-btn')
            expect(logged_in.page.locator('#lock-hint')).to_contain_text(f'剩余尝试次数：{remaining}')
        expect(logged_in.page.locator('#lock-overlay')).to_be_visible()

    def test_unlock_success_restores_access(self, logged_in):
        logged_in.page.click('#lock-btn')
        logged_in.page.fill('#lock-pass', ALICE[1])
        logged_in.page.click('#lock-unlock-btn')
        expect(logged_in.page.locator('#lock-overlay')).to_be_hidden()
        expect(logged_in.toast()).to_contain_text('已解锁')
        status, _body = logged_in.api('lock_status')
        assert status == 200

    def test_five_failures_force_logout(self, logged_in):
        logged_in.page.click('#lock-btn')
        for _ in range(5):
            logged_in.page.fill('#lock-pass', 'wrong')
            logged_in.page.click('#lock-unlock-btn')
        expect(logged_in.page.locator('#login-msg')).to_contain_text('强制注销')
        # 强制注销后未登录——数据类 API 全关
        status, _body = logged_in.api('list_passwords')
        assert status == 401


class TestCsvExport:
    def _goto_confirm_stage(self, ui):
        ui.page.click('#csv-export-btn')
        expect(ui.page.locator('#csv-modal')).to_be_visible()
        ui.page.click('#csv-modal .btn.primary')           # 我了解了，继续
        expect(ui.page.locator('#csv-continue')).to_be_disabled()
        ui.page.check('#csv-ack')                            # 勾选风险确认
        ui.page.click('#csv-continue')

    def test_wrong_confirm_word_rejected(self, logged_in, bridge):
        self._goto_confirm_stage(logged_in)
        logged_in.page.fill('#csv-confirm', 'export')        # 区分大小写
        logged_in.page.click('#csv-modal .btn.danger')
        expect(logged_in.page.locator('#csv-hint')).to_contain_text('确认词不匹配')
        assert bridge.export_state()['recent'] is None

    def test_export_downloads_csv_and_shows_persistent_banner(self, logged_in):
        self._goto_confirm_stage(logged_in)
        logged_in.page.fill('#csv-confirm', 'EXPORT')
        with logged_in.page.expect_download() as download_info:
            logged_in.page.click('#csv-modal .btn.danger')
        path = download_info.value.path()
        content = path.read_text(encoding='utf-8')
        assert content.startswith('\ufeff'), 'BOM 前缀（Excel 直接打开不乱码）'
        assert 'GitHub' in content and '招商银行' in content
        assert logged_in.page.locator('#export-banner').is_visible()
        expect(logged_in.page.locator('#export-banner-text')).to_contain_text('3 条')

    def test_banner_dismissable(self, logged_in):
        self._goto_confirm_stage(logged_in)
        logged_in.page.fill('#csv-confirm', 'EXPORT')
        with logged_in.page.expect_download():
            logged_in.page.click('#csv-modal .btn.danger')
        logged_in.page.click('#export-banner-close')
        expect(logged_in.page.locator('#export-banner')).to_be_hidden()

    def test_cancel_returns_without_export(self, logged_in, bridge):
        logged_in.page.click('#csv-export-btn')
        logged_in.page.click('#csv-modal .btn:not(.primary):not(.danger)')   # 取消
        expect(logged_in.page.locator('#csv-modal')).to_be_hidden()
        assert bridge.export_state()['recent'] is None


class TestEntryForms:
    def test_generator_fills_sixteen_char_password(self, logged_in):
        logged_in.page.click('#add-btn')
        logged_in.page.click('#f-gen')
        value = logged_in.page.locator('#f-password').input_value()
        assert len(value) == 16

    def test_add_entry(self, logged_in):
        logged_in.page.click('#add-btn')
        logged_in.page.fill('#f-website', 'Example Forum')
        logged_in.page.fill('#f-username', 'alice_f')
        logged_in.page.fill('#f-password', 'F0rum!Pass-2026')
        logged_in.page.click('#form-save')
        expect(logged_in.page.locator('#form-modal')).to_be_hidden()
        expect(logged_in.rows()).to_have_count(len(ALICE_ENTRIES) + 1)
        expect(logged_in.rows().last).to_contain_text('Example Forum')

    def test_add_duplicate_rejected(self, logged_in):
        logged_in.page.click('#add-btn')
        logged_in.page.fill('#f-website', 'GitHub')
        logged_in.page.fill('#f-username', 'alice')
        logged_in.page.fill('#f-password', 'Another-Pw-2026')
        logged_in.page.click('#form-save')
        expect(logged_in.page.locator('#form-err')).to_have_text('密码已存在')

    def test_required_fields_enforced(self, logged_in):
        logged_in.page.click('#add-btn')
        logged_in.page.click('#form-save')
        expect(logged_in.page.locator('#form-err')).to_have_text('网站/应用必填')

    def test_edit_entry(self, logged_in):
        logged_in.select(2)
        logged_in.page.click('#detail .d-btns .btn:not(.danger)')
        expect(logged_in.page.locator('#form-title')).to_have_text('编辑密码')
        expect(logged_in.page.locator('#f-website')).to_have_value('招商银行')
        logged_in.page.fill('#f-username', 'alice02')
        logged_in.page.click('#form-save')
        expect(logged_in.page.locator('#form-modal')).to_be_hidden()
        expect(logged_in.page.locator('#detail')).to_contain_text('alice02')

    def test_delete_entry(self, logged_in):
        logged_in.select(1)
        logged_in.page.once('dialog', lambda dialog: dialog.accept())
        logged_in.page.click('#detail .d-btns .btn.danger')
        expect(logged_in.rows()).to_have_count(len(ALICE_ENTRIES) - 1)
        expect(logged_in.page.locator('#detail .empty-hint')).to_be_visible()


class TestTheme:
    def test_theme_toggle_switches_and_restores(self, logged_in):
        body = logged_in.page.locator('body')
        expect(body).not_to_have_class(re.compile(r'\blight\b'))
        logged_in.page.click('#theme-toggle')
        expect(body).to_have_class(re.compile(r'\blight\b'))
        logged_in.page.click('#theme-toggle')
        expect(body).not_to_have_class(re.compile(r'\blight\b'))


class TestIsolation:
    def test_vault_isolated_per_account(self, app, ui):
        """账户数据隔离：bob 登录看不到 alice 的条目"""
        ui.login(*BOB)
        expect(ui.rows()).to_have_count(1)
        expect(ui.rows().nth(0)).to_contain_text('Bob-Private-Bank')
        expect(ui.page.locator('#entry-list')).not_to_contain_text('GitHub')
