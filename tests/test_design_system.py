"""SDS 设计系统测试——令牌完整性/QSS 纯净度/兼容层/切换（防回归生命线）"""
import re

import pytest

from utils.design_tokens import COLOR_KEYS, THEMES, ThemeValidationError, validate
from utils.qss_builder import danger_button_qss, global_qss, primary_button_qss
from utils.styles import StyleManager, ThemeManager

PLACEHOLDER_RE = re.compile(r'\{[a-z][a-z_.]+\}')


class TestThemePacks:
    @pytest.mark.parametrize('name', ['light', 'dark'])
    def test_packs_complete_and_valid(self, name):
        validate(THEMES[name], name)   # 缺键/坏值即抛

    def test_all_declared_keys_present(self):
        for name, pack in THEMES.items():
            missing = [k for k in COLOR_KEYS if k not in pack]
            assert not missing, (name, missing)

    def test_two_themes_differ_meaningfully(self):
        """两主题至少在画布/文本/accent 上不同（防止复制粘贴假主题）"""
        a, b = THEMES['light'], THEMES['dark']
        for key in ('bg.canvas', 'text.primary', 'accent.base'):
            assert a[key] != b[key], key

    def test_broken_pack_rejected(self):
        with pytest.raises(ThemeValidationError):
            validate({'bg.canvas': '#000000'}, 'broken')

    def test_bad_hex_rejected(self):
        pack = dict(THEMES['light'])
        pack['accent.base'] = 'green'
        with pytest.raises(ThemeValidationError, match='非法'):
            validate(pack, 'badhex')


class TestQssPurity:
    """QSS 纯净度防线：占位符必须全部渲染（v1.5.0 浅色全失效的回归锁）"""

    @pytest.mark.parametrize('theme', ['light', 'dark'])
    def test_global_qss_no_placeholder_leftover(self, theme):
        assert not PLACEHOLDER_RE.search(global_qss(theme))

    @pytest.mark.parametrize('theme', ['light', 'dark'])
    def test_component_qss_no_placeholder_leftover(self, theme):
        assert not PLACEHOLDER_RE.search(primary_button_qss(theme))
        assert not PLACEHOLDER_RE.search(danger_button_qss(theme))

    @pytest.mark.parametrize('theme', ['light', 'dark'])
    def test_global_qss_covers_core_components(self, theme):
        qss = global_qss(theme)
        for selector in ('QLineEdit', 'QComboBox', 'QPushButton', 'QTableWidget',
                         'QMenu', 'QScrollBar', 'QToolTip', 'QStatusBar',
                         'QHeaderView::section', 'QCheckBox::indicator'):
            assert selector in qss, f'{theme} 缺组件样式: {selector}'

    def test_states_covered(self):
        """交互四态必须在 QSS 中出现"""
        qss = global_qss('light')
        for state in (':hover', ':focus', ':pressed', ':disabled'):
            assert state in qss


class TestCompatLayer:
    def test_all_legacy_methods_token_driven(self):
        """旧 get_* 接口产物不得残留占位符（上层 13 处调用点的保障）"""
        methods = ('get_input_style', 'get_combobox_style', 'get_textarea_style',
                   'get_button_style', 'get_secondary_button_style',
                   'get_danger_button_style', 'get_dialog_style',
                   'get_main_window_style', 'get_msg_box_style')
        for m in methods:
            qss = getattr(StyleManager, m)()
            assert not PLACEHOLDER_RE.search(qss), m

    def test_legacy_palettes_real_values(self):
        """旧 PALETTES 导入必须是真实色值（v1.5.0 占位符坏死回归锁）"""
        from utils.styles import PALETTES
        for theme in ('light', 'dark'):
            for key, value in PALETTES[theme].items():
                assert value.startswith('#'), (theme, key, value)

    def test_legacy_render_still_works(self):
        qss = ThemeManager.render('color: {accent}; border: 1px solid {border};')
        assert '{' not in qss and '#' in qss

    def test_status_color(self):
        assert StyleManager.status_color('danger', 'light').startswith('#')


class TestInstantSwitch:
    def test_apply_to_app_no_qt_needed(self):
        """apply_to_app 只需带 setStyleSheet 鸭子类型对象（引擎可测）"""

        class FakeApp:
            def __init__(self):
                self.applied = None

            def setStyleSheet(self, qss):
                self.applied = qss

        app = FakeApp()
        ThemeManager.set_active('dark')
        qss = ThemeManager.apply_to_app(app)
        assert app.applied == qss
        assert 'QLineEdit' in qss

    def test_callback_fired_and_isolated(self):
        fired = []
        ThemeManager.on_change(lambda t: fired.append(t))

        def broken(t):
            raise RuntimeError('炸')
        ThemeManager.on_change(broken)

        class FakeApp:
            def setStyleSheet(self, qss):
                pass

        ThemeManager.apply_to_app(FakeApp())   # 坏回调不阻塞
        assert fired == ['dark']
        ThemeManager._callbacks.remove(broken)

    def test_switch_changes_output(self):
        ThemeManager.set_active('light')
        light = global_qss('light')
        ThemeManager.set_active('dark')
        dark = global_qss('dark')
        assert light != dark
        ThemeManager.set_active('light')   # 还原默认
