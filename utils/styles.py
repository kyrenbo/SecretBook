"""样式适配层——SDS 设计系统的兼容门面。

历史接口（StyleManager.get_* / ThemeManager.current 等）签名全部保留，
内部实现改为从 utils.design_tokens（令牌层）+ utils.qss_builder（构建层）
驱动：主题即时切换、组件四态、两套完整主题包。

旧 PALETTES 占位符坏死事故（v1.5.0 浅色 QSS 全失效）由令牌完整性
校验从结构上杜绝，见 design_tokens.validate()。
"""
from __future__ import annotations

from typing import ClassVar

from . import design_tokens
from .qss_builder import danger_button_qss, global_qss, primary_button_qss, status_text_qss

# ---------------------------------------------------------------------------
# ThemeManager：主题注册/读取/切换 + app 级一键换装
# ---------------------------------------------------------------------------


class ThemeManager:
    """主题管理（设计系统门面）"""

    THEMES = tuple(design_tokens.THEMES)
    SETTINGS_KEY = 'theme'

    _active = 'light'
    _callbacks: ClassVar[list] = []   # 切换后通知（runtime re-theme 扩展点）

    @classmethod
    def current(cls) -> str:
        return cls._active

    @classmethod
    def set_active(cls, theme: str):
        if theme not in cls.THEMES:
            raise ValueError(f'未知主题: {theme}')
        cls._active = theme

    @classmethod
    def on_change(cls, callback):
        """注册切换回调（app 级换装后通知窗口刷新局部样式）"""
        if callback not in cls._callbacks:
            cls._callbacks.append(callback)

    @classmethod
    def apply_to_app(cls, app) -> str:
        """把当前主题的全局样式表应用到 QApplication（即时换装，无需重启）。

        返回所应用的 QSS（测试断言用）。已注册回调同步触发。
        """
        qss = global_qss(cls._active)
        app.setStyleSheet(qss)
        for cb in cls._callbacks:
            try:
                cb(cls._active)
            except Exception as exc:
                print(f'[theme] 回调失败（已跳过）: {exc}')
        return qss

    # ---- 旧模板渲染接口（历史调用兼容；新代码请直接用 qss_builder）----

    @classmethod
    def render(cls, template: str, theme: str | None = None) -> str:
        """把旧模板中的 {border}/{accent}/... 旧键替换为当前主题令牌值"""
        pack = design_tokens.tokens(theme or cls._active)
        legacy = {
            'bg': pack['bg.canvas'],
            'bg_alt': pack['table.zebra'],
            'surface': pack['bg.surface'],
            'text': pack['text.primary'],
            'text_muted': pack['text.muted'],
            'border': pack['border.strong'],
            'input_bg': pack['input.bg'],
            'input_focus_bg': pack['input.bg.focus'],
            'accent': pack['accent.base'],
            'danger': pack['status.danger'],
            'scroll': pack['text.disabled'],
        }
        out = template
        for key, color in legacy.items():
            out = out.replace('{' + key + '}', color)
        return out


class StyleManager:
    """组件级样式（兼容门面；全局样式已由 ThemeManager.apply_to_app 覆盖，
    这些方法用于需要特殊化的控件）"""

    @staticmethod
    def get_input_style():
        return ThemeManager.render("""
            QLineEdit {
                border: 1.5px solid {border};
                border-radius: 8px;
                padding: 5px 10px;
                font-size: 13px;
                background-color: {input_bg};
                color: {text};
                margin: 10px 0px;
            }
            QLineEdit:focus {
                border: 2px solid {accent};
                background-color: {input_focus_bg};
                padding: 4.5px 9.5px;
            }
            QLineEdit:hover {
                border-color: {text_muted};
            }
        """)

    @staticmethod
    def get_combobox_style():
        return ThemeManager.render("""
            QComboBox {
                border: 1.5px solid {border};
                border-radius: 8px;
                padding: 5px 10px;
                background-color: {input_bg};
                color: {text};
                margin: 10px 0px;
                min-width: 120px;
            }
            QComboBox:focus { border: 2px solid {accent}; }
            QComboBox:hover { border-color: {text_muted}; }
            QComboBox::drop-down { border: none; width: 20px; }
            QComboBox QAbstractItemView {
                background: {surface}; color: {text};
                border: 1px solid {border};
                selection-background-color: {accent_soft_placeholder};
                selection-color: {text};
            }
        """).replace('{accent_soft_placeholder}',
                     design_tokens.tokens(ThemeManager.current())['accent.soft'])

    @staticmethod
    def get_textarea_style():
        return ThemeManager.render("""
            QPlainTextEdit, QTextEdit {
                border: 1.5px solid {border};
                border-radius: 8px;
                padding: 6px 10px;
                background-color: {input_bg};
                color: {text};
            }
            QPlainTextEdit:focus, QTextEdit:focus { border: 2px solid {accent}; }
        """)

    @staticmethod
    def get_button_style():
        """主强调按钮"""
        return primary_button_qss(ThemeManager.current())

    @staticmethod
    def get_secondary_button_style():
        """次级按钮（全局默认已覆盖；保留接口给显式调用点）"""
        return ThemeManager.render("""
            QPushButton {
                background-color: {surface};
                color: {text};
                border: 1.5px solid {border};
                border-radius: 8px;
                padding: 6px 16px;
            }
            QPushButton:hover { background-color: {bg}; border-color: {text_muted}; }
            QPushButton:pressed { background-color: {bg_alt}; }
            QPushButton:disabled { color: {text_muted}; border-color: {border}; }
        """)

    @staticmethod
    def get_danger_button_style():
        """危险动作按钮"""
        return danger_button_qss(ThemeManager.current())

    @staticmethod
    def get_dialog_style():
        return ThemeManager.render("""
            QDialog { background-color: {bg}; }
            QLabel { color: {text}; background: transparent; }
        """)

    @staticmethod
    def get_main_window_style():
        return ThemeManager.render("""
            QMainWindow { background-color: {bg}; }
        """)

    @staticmethod
    def get_msg_box_style():
        return ThemeManager.render("""
            QMessageBox { background-color: {surface}; }
            QMessageBox QLabel { color: {text}; background: transparent; }
            QMessageBox QPushButton {
                background-color: {surface}; color: {text};
                border: 1.5px solid {border}; border-radius: 8px; padding: 6px 16px;
            }
            QMessageBox QPushButton:hover { background-color: {bg}; border-color: {accent}; }
        """)

    # ---- 状态色取色（供状态文字/徽标代码着色）----

    @staticmethod
    def status_color(kind: str, theme: str | None = None) -> str:
        return status_text_qss(theme or ThemeManager.current(), kind)


# 旧导入兼容：`from utils.styles import PALETTES` 的调用方读到的
# 是新语义令牌包（legacy 键同时保留）
def __getattr__(name):
    if name == 'PALETTES':
        out = {}
        for theme_name in design_tokens.THEMES:
            pack = design_tokens.tokens(theme_name)
            out[theme_name] = {
                'bg': pack['bg.canvas'], 'bg_alt': pack['table.zebra'],
                'surface': pack['bg.surface'], 'text': pack['text.primary'],
                'text_muted': pack['text.muted'], 'border': pack['border.strong'],
                'input_bg': pack['input.bg'], 'input_focus_bg': pack['input.bg.focus'],
                'accent': pack['accent.base'], 'danger': pack['status.danger'],
                'scroll': pack['text.disabled'],
            }
        return out
    raise AttributeError(name)
