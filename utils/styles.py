# ---------------------------------------------------------------------------
# 主题调色板（浅色/深色）——样式模板中的占位符由 ThemeManager 渲染
# ---------------------------------------------------------------------------

PALETTES = {
    'light': {
        'bg': '{surface}',
        'bg_alt': '{bg_alt}',
        'surface': '{surface}',
        'text': '{text}',
        'text_muted': '{text_muted}',
        'border': '{border}',
        'input_bg': '{surface}',
        'input_focus_bg': '{input_focus_bg}',
        'accent': '{accent}',
        'danger': '{danger}',
        'scroll': '{scroll}',
    },
    'dark': {
        'bg': '#1e2126',
        'bg_alt': '#26292e',
        'surface': '#2b2f36',
        'text': '#d8dce2',
        'text_muted': '#9aa2ad',
        'border': '#3a3f47',
        'input_bg': '#31363e',
        'input_focus_bg': '#3a4048',
        'accent': '#5cb860',
        'danger': '#e05d5d',
        'scroll': '#4a4f57',
    },
}


class ThemeManager:
    """主题管理：读取/保存主题选择，渲染样式模板"""

    THEMES = ('light', 'dark')
    SETTINGS_KEY = 'theme'

    # 当前激活主题（styles 层不依赖 Qt；持久化由调用方用 QSettings 完成）
    _active = 'light'

    @classmethod
    def current(cls) -> str:
        """当前主题（styles 层零 Qt 依赖——持久化由 UI 层负责）"""
        return cls._active

    @classmethod
    def set_active(cls, theme: str):
        if theme not in cls.THEMES:
            raise ValueError(f'未知主题: {theme}')
        cls._active = theme

    @classmethod
    def render(cls, template: str, theme: str | None = None) -> str:
        """把样式模板中的 {bg}/{text} 等占位符替换为对应调色板颜色"""
        palette = PALETTES[theme or cls.current()]
        out = template
        for key, color in palette.items():
            out = out.replace('{' + key + '}', color)
        return out


class StyleManager:
    """样式管理器"""

    @staticmethod
    def get_input_style():
        """获取输入框样式（随主题渲染）"""
        return ThemeManager.render("""
            QLineEdit {
                border: 2px solid {border};
                border-radius: 8px;
                padding: 5px 10px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                background-color: {input_bg};
                color: {text};
                margin: 10px 0px;
            }
            QLineEdit:focus {
                border-color: {accent};
                background-color: {input_focus_bg};
            }
            QLineEdit:hover {
                border-color: {scroll};
            }
        """)

    @staticmethod
    def get_combobox_style():
        """获取下拉框样式"""
        return ThemeManager.render("""
            QComboBox {
                border: 2px solid {border};
                border-radius: 8px;
                padding: 5px 10px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                background-color: {surface};
                margin: 10px 0px;
                min-width: 120px;
                padding-right: 25px;
            }
            QComboBox:focus {
                border-color: {accent};
                background-color: {input_focus_bg};
            }
            QComboBox:hover {
                border-color: {scroll};
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 20px;
                border-left-width: 1px;
                border-left-color: {border};
                border-left-style: solid;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
                background-color: #f8f8f8;
            }
            QComboBox::drop-down:hover {
                background-color: #e8e8e8;
            }
            QComboBox::down-arrow {
                image: none;
                font-family: 'Arial';
                font-size: 12px;
                color: #666666;
                width: 12px;
                height: 12px;
            }
            QComboBox::down-arrow:after {
                content: '▼';
            }
            QComboBox::down-arrow:hover {
                border-top-color: #333333;
            }
            QComboBox QAbstractItemView {
                border: 2px solid {border};
                border-radius: 8px;
                background-color: {surface};
                selection-background-color: {accent};
                selection-color: white;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                padding: 5px;
                outline: none;
            }
            QComboBox QAbstractItemView::item {
                padding: 8px 10px;
                border-radius: 4px;
                margin: 1px;
                min-height: 20px;
            }
            QComboBox QAbstractItemView::item:hover {
                background-color: #f0f8f0;
                color: {text};
            }
            QComboBox QAbstractItemView::item:selected {
                background-color: {accent};
                color: white;
            }
        """)

    @staticmethod
    def get_textarea_style():
        """获取文本域样式"""
        return ThemeManager.render("""
            QTextEdit {
                border: 2px solid {border};
                border-radius: 8px;
                padding: 5px 10px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                background-color: {surface};
                margin: 5px 0px;
                min-height: 50px;
            }
            QTextEdit:focus {
                border-color: {accent};
                background-color: {input_focus_bg};
            }
            QTextEdit:hover {
                border-color: {scroll};
            }
        """)

    @staticmethod
    def get_button_style():
        """获取按钮样式"""
        return ThemeManager.render("""
            QPushButton {
                background-color: {accent};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                font-weight: 500;
                margin: 5px 2px;
            }
            QPushButton:hover {
                background-color: #45a049;
                transform: translateY(-1px);
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
        """)

    @staticmethod
    def get_secondary_button_style():
        """获取次要按钮样式"""
        return ThemeManager.render("""
            QPushButton {
                background-color: #f0f0f0;
                color: #333333;
                border: none;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                font-weight: 500;
                margin: 5px 2px;
            }
            QPushButton:hover {
                background-color: #e8e8e8;
                border-color: {scroll};
            }
            QPushButton:pressed {
                background-color: #d8d8d8;
            }
        """)

    @staticmethod
    def get_danger_button_style():
        """获取危险按钮样式"""
        return ThemeManager.render("""
            QPushButton {
                background-color: #f44336;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                font-weight: 500;
                margin: 5px 2px;
            }
            QPushButton:hover {
                background-color: #da190b;
            }
            QPushButton:pressed {
                background-color: #c62828;
            }
        """)

    @staticmethod
    def get_dialog_style():
        """获取对话框样式"""
        return ThemeManager.render("""
            QDialog {
                background-color: {surface};
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
            }
            QLabel {
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                color: #333333;
                margin: 5px 0px;
            }
        """)

    @staticmethod
    def get_main_window_style():
        """获取主窗口样式"""
        return ThemeManager.render("""
            QMainWindow {
                background-color: #f5f5f5;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
            }
            QWidget {
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
            }
        """)

    @staticmethod
    def get_msg_box_style():
        """获取消息提示样式"""
        return ThemeManager.render("""
            QMessageBox {
                background-color: {surface};
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                border-radius: 8px;
            }
            QMessageBox QLabel {
                color: #333333;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
            }
            QMessageBox QPushButton {
                background-color: {accent};
                color: white;
                min-width: 80px;
                min-height: 30px;
                border: none;
                border-radius: 5px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', 'Segoe UI', Arial, sans-serif;
                margin: 5px;
            }
            QMessageBox QPushButton:hover {
                background-color: #45a049;
            }
            QMessageBox QPushButton:pressed {
                background-color: #3d8b40;
            }
        """)
