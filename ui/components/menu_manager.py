from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QAction, QActionGroup

from utils import design_tokens
from utils.i18n import set_language, t
from utils.styles import ThemeManager


class MenuManager(QObject):
    """菜单管理器"""

    # 信号定义
    add_password_requested = Signal()
    export_requested = Signal()
    import_requested = Signal()
    logout_requested = Signal()
    about_requested = Signal()
    auto_lock_changed = Signal(int)  # 分钟数，0=禁用
    health_report_requested = Signal()
    export_csv_requested = Signal()
    import_keepass_requested = Signal()
    stats_requested = Signal()
    seclog_requested = Signal()
    clipboard_clear_changed = Signal(int)  # 1=开启 0=关闭
    lock_overlay_changed = Signal(bool)   # True=开启遮罩功能
    tray_minimize_changed = Signal(int)    # 1=开启 0=关闭
    theme_changed = Signal(str)            # 'light' / 'dark'
    language_changed = Signal(str)         # 'zh' / 'en'

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.setup_menu()

    def setup_menu(self):
        """设置菜单"""
        menubar = self.main_window.menuBar()
        self.apply_menu_styles(menubar)

        # 文件菜单
        self.create_file_menu(menubar)

        # 工具菜单
        self.create_tools_menu(menubar)

        # 设置菜单
        self.create_settings_menu(menubar)

        # 帮助菜单
        self.create_help_menu(menubar)

    def create_tools_menu(self, menubar):
        """创建工具菜单"""
        tools_menu = menubar.addMenu(t('工具'))

        health_action = QAction(t('🏥 密码健康报告'), self.main_window)
        health_action.setShortcut('Ctrl+H')
        health_action.triggered.connect(self.health_report_requested.emit)
        tools_menu.addAction(health_action)

        tools_menu.addSeparator()

        csv_action = QAction(t('📄 导出 CSV（明文，高危）'), self.main_window)
        csv_action.triggered.connect(self.export_csv_requested.emit)
        tools_menu.addAction(csv_action)

        keepass_action = QAction(t('📥 从 KeePass CSV 导入…'), self.main_window)
        keepass_action.triggered.connect(self.import_keepass_requested.emit)
        tools_menu.addAction(keepass_action)

        stats_action = QAction(t('📊 密码库统计'), self.main_window)
        stats_action.setShortcut('Ctrl+G')
        stats_action.triggered.connect(self.stats_requested.emit)
        tools_menu.addAction(stats_action)

        seclog_action = QAction(t('🛡️ 安全日志'), self.main_window)
        seclog_action.triggered.connect(self.seclog_requested.emit)
        tools_menu.addAction(seclog_action)

    def create_settings_menu(self, menubar):
        """创建设置菜单"""
        settings_menu = menubar.addMenu(t('设置'))

        auto_lock_menu = settings_menu.addMenu(t('空闲自动锁定'))

        self._lock_group = QActionGroup(self.main_window)
        self._lock_group.setExclusive(True)   # 单选互斥（原为 QAction 死代码，首次运行时冒烟揪出）

        settings = QSettings('SecretBook', 'AppSettings')
        current = int(settings.value('auto_lock_minutes', 10))

        options = [(0, t('不启用')), (5, '5 分钟'), (10, '10 分钟'),
                   (15, '15 分钟'), (30, '30 分钟')]
        for minutes, label in options:
            action = QAction(label, self.main_window)
            action.setCheckable(True)
            action.setChecked(minutes == current)
            action.triggered.connect(
                lambda checked, m=minutes: self._on_auto_lock_changed(m))
            self._lock_group.addAction(action)
            auto_lock_menu.addAction(action)

        settings_menu.addSeparator()

        # 剪贴板自动清空开关（默认开）
        clipboard_action = QAction('复制密码后 30 秒自动清空剪贴板', self.main_window)
        clipboard_action.setCheckable(True)
        clipboard_action.setChecked(bool(int(
            QSettings('SecretBook', 'AppSettings').value('clipboard_auto_clear', 1))))
        clipboard_action.triggered.connect(
            lambda checked: self._on_clipboard_clear_changed(checked))
        settings_menu.addAction(clipboard_action)

        settings_menu.addSeparator()

        # 锁屏遮罩开关（Ctrl+L 手动软锁定，默认开）
        lock_overlay_action = QAction('锁屏遮罩（Ctrl+L 快速锁定）', self.main_window)
        lock_overlay_action.setCheckable(True)
        from utils.lock_overlay import read_enabled_setting
        lock_overlay_action.setChecked(read_enabled_setting(
            QSettings('SecretBook', 'AppSettings')))
        lock_overlay_action.triggered.connect(
            lambda checked: self._on_lock_overlay_changed(checked))
        settings_menu.addAction(lock_overlay_action)

        settings_menu.addSeparator()

        # 主题切换
        theme_menu = settings_menu.addMenu('主题')
        current_theme = str(QSettings('SecretBook', 'AppSettings')
                            .value('theme', 'light'))
        for theme_id, label in (('light', '☀ 浅色'), ('dark', '🌙 深色')):
            action = QAction(label, self.main_window)
            action.setCheckable(True)
            action.setChecked(theme_id == current_theme)
            action.triggered.connect(
                lambda checked, t=theme_id: self._on_theme_changed(t))
            theme_menu.addAction(action)

        settings_menu.addSeparator()

        # 语言切换（即时生效 + QSettings 持久化，对齐主题切换模式）
        lang_menu = settings_menu.addMenu('语言')
        current_lang = str(QSettings('SecretBook', 'AppSettings')
                           .value('language', 'zh'))
        self._lang_group = QActionGroup(self.main_window)
        self._lang_group.setExclusive(True)
        for lang_id, label in (('zh', '中文'), ('en', 'English')):
            action = QAction(label, self.main_window)
            action.setCheckable(True)
            action.setChecked(lang_id == current_lang)
            action.triggered.connect(
                lambda checked, lang_id=lang_id: self._on_language_changed(lang_id))
            self._lang_group.addAction(action)
            lang_menu.addAction(action)

        settings_menu.addSeparator()

        # 关闭窗口时最小化到系统托盘（默认关闭）
        tray_action = QAction('关闭窗口时最小化到系统托盘', self.main_window)
        tray_action.setCheckable(True)
        tray_action.setChecked(bool(
            QSettings('SecretBook', 'AppSettings')
            .value('minimize_to_tray', False) in (True, 'true', '1')))
        tray_action.triggered.connect(
            lambda checked: self._on_tray_minimize_changed(checked))
        settings_menu.addAction(tray_action)

    def _on_language_changed(self, lang: str):
        """保存语言设置并广播（主窗口订阅后重刷菜单栏文案）"""
        QSettings('SecretBook', 'AppSettings').setValue('language', lang)
        set_language(lang)
        self.language_changed.emit(lang)

    def _on_theme_changed(self, theme: str):
        """主题切换广播（持久化由 main_window 完成）"""
        self.theme_changed.emit(theme)

    def _on_tray_minimize_changed(self, checked: bool):
        """保存托盘最小化开关并广播"""
        QSettings('SecretBook', 'AppSettings').setValue('minimize_to_tray', bool(checked))
        self.tray_minimize_changed.emit(int(checked))

    def _on_clipboard_clear_changed(self, checked: bool):
        """保存剪贴板清空开关并广播"""
        QSettings('SecretBook', 'AppSettings').setValue(
            'clipboard_auto_clear', int(checked))
        self.clipboard_clear_changed.emit(int(checked))

    def _on_lock_overlay_changed(self, checked: bool):
        """保存锁屏遮罩开关并广播（True=1 / False=0 统一布尔口径）"""
        from utils.lock_overlay import write_enabled_setting
        write_enabled_setting(QSettings('SecretBook', 'AppSettings'), checked)
        self.lock_overlay_changed.emit(bool(checked))

    def _on_auto_lock_changed(self, minutes: int):
        """保存自动锁定设置并广播"""
        QSettings('SecretBook', 'AppSettings').setValue('auto_lock_minutes', minutes)
        self.auto_lock_changed.emit(minutes)

    def retranslate_menus(self, menubar):
        """语言切换后重建菜单栏（菜单项文案全走 t()，重建即重刷）"""
        menubar.clear()
        self.setup_menu()

    def apply_menu_styles(self, menubar):
        """应用菜单样式"""
        t = design_tokens.tokens(ThemeManager.current())
        menubar.setStyleSheet(f"""
            QMenuBar {{
                background-color: {t['bg.surface']};
                color: {t['text.secondary']};
                border-bottom: 1px solid {t['border.strong']};
                font-size: {t['size.base']};
                font-family: {t['font.ui']};
                padding: 5px;
            }}
            QMenuBar::item {{
                padding: 8px 12px;
                margin: 2px;
                border-radius: {t['radius.sm']};
            }}
            QMenuBar::item:selected {{
                background-color: {t['menu.hover']};
            }}
            QMenu {{
                background-color: {t['menu.bg']};
                border: 1px solid {t['border.strong']};
                border-radius: {t['radius.sm']};
                padding: 5px;
            }}
            QMenu::item {{
                padding: 6px 15px;
                border-radius: {t['radius.sm']};
            }}
            QMenu::item:selected {{
                background-color: {t['menu.hover']};
            }}
        """)

    def create_file_menu(self, menubar):
        """创建文件菜单"""
        file_menu = menubar.addMenu('文件')

        # 添加密码
        add_action = QAction('添加密码', self.main_window)
        add_action.setShortcut('Ctrl+N')
        add_action.triggered.connect(self.add_password_requested.emit)
        file_menu.addAction(add_action)

        file_menu.addSeparator()

        # 导出密码
        export_action = QAction('导出密码...', self.main_window)
        export_action.setShortcut('Ctrl+E')
        export_action.triggered.connect(self.export_requested.emit)
        file_menu.addAction(export_action)

        # 导入密码
        import_action = QAction('导入密码...', self.main_window)
        import_action.setShortcut('Ctrl+I')
        import_action.triggered.connect(self.import_requested.emit)
        file_menu.addAction(import_action)

        file_menu.addSeparator()

        # 注销
        logout_action = QAction('注销', self.main_window)
        logout_action.triggered.connect(self.logout_requested.emit)
        file_menu.addAction(logout_action)

        # 退出
        exit_action = QAction('退出', self.main_window)
        exit_action.setShortcut('Ctrl+Q')
        exit_action.triggered.connect(self.main_window.close)
        file_menu.addAction(exit_action)

    def create_help_menu(self, menubar):
        """创建帮助菜单"""
        help_menu = menubar.addMenu('帮助')

        about_action = QAction('关于', self.main_window)
        about_action.triggered.connect(self.about_requested.emit)
        help_menu.addAction(about_action)
