"""图标系统测试——纯字符串层（零 Qt）"""
import pytest

from ui.icons import available_icons, icon_svg


class TestIconSvg:
    def test_known_icon_renders_with_color(self):
        svg = icon_svg('shield', '#3aa564')
        assert svg.startswith('<svg')
        assert 'stroke="#3aa564"' in svg
        assert 'viewBox="0 0 24 24"' in svg

    def test_unknown_icon_raises(self):
        with pytest.raises(KeyError, match='未知图标'):
            icon_svg('nope', '#fff')

    def test_registry_core_set(self):
        """核心图标必须在册（导航/动作/领域三类）"""
        names = set(available_icons())
        assert {'shield', 'list', 'pulse', 'clock', 'gear', 'search',
                'plus', 'copy', 'edit', 'trash', 'key', 'lock'} <= names

    def test_color_injection_per_call(self):
        a = icon_svg('lock', '#ffffff')
        b = icon_svg('lock', '#000000')
        assert a != b and '#ffffff' in a and '#000000' in b

    def test_stroke_width_param(self):
        assert 'stroke-width="2.5"' in icon_svg('plus', '#fff', stroke_width=2.5)
