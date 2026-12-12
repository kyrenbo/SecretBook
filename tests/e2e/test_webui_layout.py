"""工作台布局冒烟——锁住「真实入口的渲染结果」。

背景：bed4cea 重写了 app.css 却没同步 index.html，CSS 里没有 .rail-btn 规则，
导航 SVG 失去尺寸约束撑成巨图、搜索框退回浏览器默认样式。这个状态在生产入口
存在了四天没人发现——因为当时的验收只拍了带内联 CSS 的独立 demo 页。
这些用例直接量真实入口的盒子模型，结构再错位立刻红。
"""
import pytest

from .conftest import expect

pytestmark = pytest.mark.e2e


def box(page, selector):
    return page.locator(selector).first.bounding_box()


class TestSidebar:
    def test_rail_is_fixed_width_sidebar(self, logged_in):
        rail = box(logged_in.page, '.rail')
        assert rail['width'] == pytest.approx(220, abs=1), rail
        assert rail['height'] == pytest.approx(740, abs=1), '侧栏应撑满视口高度'

    def test_nav_icons_are_bounded(self, logged_in):
        """导航图标必须是 16px 级的小图标（错位时是 ~200px 的巨图）"""
        icons = logged_in.page.locator('.rail-item svg')
        expect(icons.first).to_be_visible()
        for i in range(icons.count()):
            b = icons.nth(i).bounding_box()
            assert b['width'] <= 20 and b['height'] <= 20, f'第 {i} 个导航图标尺寸失控: {b}'

    def test_nav_items_have_text_labels(self, logged_in):
        """带文字标签（不是只有 title 提示的纯图标）"""
        labels = [t.strip() for t in logged_in.page.locator(
            '.rail-nav .rail-item > span:first-of-type').all_inner_texts()]
        assert labels == ['全部条目', '安全总览', '统计', '安全日志'], labels

    def test_sidebar_fits_in_viewport(self, logged_in):
        """侧栏底部操作区不得溢出视口（错位时整列按钮撑出屏幕）"""
        foot = box(logged_in.page, '.rail-foot')
        assert foot['y'] + foot['height'] <= 740, foot

    def test_search_input_is_styled(self, logged_in):
        styles = logged_in.page.evaluate(
            """() => { const s = getComputedStyle(document.getElementById('search'));
                       return [s.borderTopWidth, s.borderTopStyle, s.borderRadius,
                               s.backgroundColor, s.paddingLeft]; }""")
        assert styles[0] == '1px' and styles[1] == 'solid', styles
        assert styles[2] == '8px', styles
        assert styles[4] == '11px', styles

    def test_sidebar_counts_reflect_vault(self, logged_in):
        expect(logged_in.page.locator('#cnt-entries')).to_have_text('3')
        # alice 有 1 条弱密码 → 安全总览徽标显示待处理数
        expect(logged_in.page.locator('#cnt-health')).to_have_text('1')

    def test_nav_item_activatable_by_keyboard(self, logged_in):
        item = logged_in.page.locator('.rail-item[data-nav="stats"]')
        item.focus()
        logged_in.page.keyboard.press('Enter')
        expect(logged_in.page.locator('#page-stats')).to_be_visible()


class TestDetailPanel:
    def test_secondary_button_has_visible_border_in_both_themes(self, logged_in):
        logged_in.select(2)
        expect(logged_in.page.locator('#d-edit')).to_be_visible()
        for theme in ('dark', 'light'):
            styles = logged_in.page.evaluate(
                """() => { const s = getComputedStyle(document.getElementById('d-edit'));
                           return [s.borderTopWidth, s.borderTopStyle, s.borderTopColor]; }""")
            assert styles[0] == '1px' and styles[1] == 'solid', f'{theme}: 次级按钮无描边 {styles}'
            if theme == 'dark':
                logged_in.page.click('#theme-toggle')

    def test_totp_box_is_a_bordered_card_with_countdown(self, logged_in):
        logged_in.select(0)
        styles = logged_in.page.evaluate(
            """() => { const s = getComputedStyle(document.getElementById('totp-box'));
                       return [s.borderTopWidth, s.borderTopStyle, s.borderRadius]; }""")
        assert styles == ['1px', 'solid', '8px'], styles
        bar = logged_in.page.locator('#totp-bar')
        expect(bar).to_be_visible()
        # 轮询每秒一次：等第一帧写入内联宽度
        logged_in.page.wait_for_function(
            "() => document.getElementById('totp-bar').style.width !== ''")
        width = logged_in.page.evaluate(
            "() => document.getElementById('totp-bar').style.width")
        assert width.endswith('%'), f'倒计时条应随剩余秒数变化: {width!r}'

    def test_list_row_shows_category_and_2fa_badge(self, logged_in):
        first = logged_in.rows().nth(0)
        expect(first.locator('.entry-cat')).to_have_text('工作')
        expect(first.locator('.badge')).to_have_text('2FA')
        expect(logged_in.rows().nth(1).locator('.badge')).to_have_count(0)

    def test_empty_vault_shows_onboarding_hint(self, app, ui):
        """空库与「搜不到」是两种状态，文案不能混用"""
        from .conftest import CAROL
        ui.login(*CAROL)
        expect(ui.rows()).to_have_count(0)
        expect(ui.page.locator('#entry-list .empty-hint')).to_contain_text('密码库还是空的')
        expect(ui.page.locator('#cnt-entries')).to_have_text('')


class TestTheme:
    def test_theme_label_names_the_target_theme(self, logged_in):
        expect(logged_in.page.locator('#theme-label')).to_have_text('浅色主题')
        logged_in.page.click('#theme-toggle')
        expect(logged_in.page.locator('#theme-label')).to_have_text('深色主题')


class TestLogin:
    def test_username_focused_on_open(self, ui):
        assert ui.page.evaluate("() => document.activeElement.id") == 'login-user'

    def test_enter_in_username_moves_to_password(self, ui):
        ui.page.fill('#login-user', 'alice')
        ui.page.keyboard.press('Enter')
        assert ui.page.evaluate("() => document.activeElement.id") == 'login-pass'
