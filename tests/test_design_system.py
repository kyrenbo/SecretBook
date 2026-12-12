"""SDS 设计系统测试——令牌完整性/QSS 纯净度/兼容层/切换（防回归生命线）"""
import re
from pathlib import Path
from typing import ClassVar

import pytest

from utils.design_tokens import COLOR_KEYS, THEMES, ThemeValidationError, validate
from utils.qss_builder import danger_button_qss, global_qss, primary_button_qss
from utils.styles import StyleManager, ThemeManager

PLACEHOLDER_RE = re.compile(r'\{[a-z][a-z_.]+\}')
QSS_BUILDERS = (global_qss, primary_button_qss, danger_button_qss)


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


class TestQssWellFormed:
    """QSS 形态防线：交给 Qt 的必须是一张它解析得了的样式表。

    占位符检查（TestQssPurity）不够：模板曾按 f-string 习惯写成 {{ }}，而它们是
    普通字符串，令牌替换并不还原花括号——占位符确实都替换了，上面的用例全绿，
    Qt 却解析失败，整张应用样式表被静默丢弃，全局主题因此从未生效过。
    （Qt 实际画出来的像素见 tests/test_desktop_theme.py）
    """

    @pytest.mark.parametrize('theme', ['light', 'dark'])
    def test_no_escaped_braces(self, theme):
        for build in QSS_BUILDERS:
            qss = build(theme)
            assert '{{' not in qss and '}}' not in qss

    @pytest.mark.parametrize('theme', ['light', 'dark'])
    def test_every_rule_is_one_selector_block(self, theme):
        """去掉注释后，每条规则都是 `选择器 { 声明 }`：花括号成对、不嵌套、不为空"""
        qss = re.sub(r'/\*.*?\*/', '', global_qss(theme), flags=re.S)
        rules = [rule.strip() for rule in qss.split('}') if rule.strip()]
        assert len(rules) > 20
        for rule in rules:
            assert rule.count('{') == 1, f'花括号不成对: {rule[:60]}'
            selector, _, declarations = rule.partition('{')
            assert selector.strip() and declarations.strip(), f'空规则: {rule[:60]}'

    @pytest.mark.parametrize('theme', ['light', 'dark'])
    def test_component_qss_is_one_rule_each(self, theme):
        for build in (primary_button_qss, danger_button_qss):
            qss = build(theme)
            assert qss.count('{') == qss.count('}') == qss.count('QPushButton')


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


class TestNoHardcodedColors:
    """R4 令牌迁移守口：名单内 UI 文件必须保持零硬编码 hex（每迁一个文件加一行名单）"""

    MIGRATED: ClassVar[list[str]] = [
        'ui/components/password_table.py',
        'ui/detail_dialog.py',
        'ui/main_window.py',
        'ui/security_log_dialog.py',
        'ui/health_dialog.py',
        'ui/password_dialog.py',
        'ui/stats_dialog.py',
        'ui/login_dialog.py',
        'ui/components/menu_manager.py',
        'ui/csv_warning_dialog.py',
    ]
    HEX_RE = re.compile(r'#[0-9a-fA-F]{6}\b')

    def test_migrated_files_are_token_pure(self):
        root = Path(__file__).resolve().parent.parent
        offenders = []
        for rel in self.MIGRATED:
            text = (root / rel).read_text(encoding='utf-8')
            hits = self.HEX_RE.findall(text)
            if hits:
                offenders.append(f'{rel}: {len(hits)} 处 {hits[:3]}')
        assert not offenders, f'已迁移文件又混入硬编码色值: {offenders}'

    def test_new_status_keys_present_in_all_themes(self):
        """状态色三态 + 中性族必须逐主题定义（validate 全键校验之外的重点守护）"""
        new_keys = [k for k in COLOR_KEYS if k.startswith('neutral')
                    or (('.hover' in k or '.pressed' in k)
                        and k.startswith('status.'))]
        assert len(new_keys) == 11
        for theme in THEMES:
            for key in new_keys:
                assert key in THEMES[theme], f'{theme} 缺 {key}'
