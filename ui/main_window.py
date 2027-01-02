import os

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from utils import design_tokens
from utils.app_info import app_version
from utils.clipboard_guard import ClipboardGuard
from utils.csv_export import export_to_csv_file
from utils.data_manager import DataManager
from utils.i18n import t as _t
from utils.icon_manager import IconManager
from utils.lock_overlay import LockOverlayState, read_enabled_setting
from utils.privacy_mode import PrivacyModeState
from utils.security_log import SecurityLog
from utils.session_guard import SessionGuard
from utils.styles import StyleManager, ThemeManager
from utils.tray_policy import read_minimize_setting, should_minimize_to_tray

from .components.detail_panel import DetailPanelWidget
from .components.entry_list import EntryListWidget
from .components.health_dashboard import HealthDashboardWidget
from .components.lock_overlay import LockOverlayWidget
from .components.menu_manager import MenuManager
from .components.quick_search import QuickSearchDialog
from .components.system_tray import SystemTray
from .components.toolbar import ToolbarWidget
from .csv_warning_dialog import CsvWarningDialog
from .detail_dialog import EntryDetailDialog
from .handlers.import_export_handler import ImportExportHandler
from .handlers.password_handler import PasswordHandler
from .health_dialog import HealthReportDialog
from .security_log_dialog import SecurityLogDialog
from .stats_dialog import StatsDialog


class MainWindow(QMainWindow):
    """主窗口 - 重构后的简洁版本"""

    def __init__(self, data_manager: DataManager):
        super().__init__()
        self.data_manager = data_manager
        self.passwords = []

        # 初始化组件
        self.init_components()
        self.setup_ui()
        self.connect_signals()
        self.apply_styles()
        self.load_passwords()

    def init_components(self):
        """初始化组件"""
        # 创建处理器
        self.password_handler = PasswordHandler(self.data_manager, self)
        self.import_export_handler = ImportExportHandler(self.data_manager, self)

        # 创建UI组件
        self.toolbar = ToolbarWidget()
        self.entry_list = EntryListWidget()
        self.detail_panel = DetailPanelWidget()
        self.health_dashboard = HealthDashboardWidget()
        self.quick_search = QuickSearchDialog(self)
        self.menu_manager = MenuManager(self)

        # 应用设置（一次创建，剪贴板/自动锁定共用）
        settings = QSettings('SecretBook', 'AppSettings')

        # 剪贴板自动清空（复制密码 30 秒后，若剪贴板未被改动则清除）
        self._clipboard_clear_timer = QTimer(self)
        self._clipboard_clear_timer.setSingleShot(True)
        self._clipboard_clear_timer.setInterval(30_000)
        self._clipboard_clear_timer.timeout.connect(self._clear_copied_clipboard)
        self._copied_secret = None
        self.clipboard_clear_enabled = bool(int(
            settings.value('clipboard_auto_clear', 1)))  # 默认开启

        # 空闲自动锁定守卫（间隔从设置读取，默认 10 分钟）
        lock_minutes = int(settings.value('auto_lock_minutes', 10))
        self.session_guard = SessionGuard(lock_minutes, self)
        self.session_guard.lock_required.connect(self.force_lock)

        # 应用级事件过滤器：任何用户交互都视为活动
        QApplication.instance().installEventFilter(self)

        # 主题（QSettings 持久化，启动时应用）
        theme = ThemeManager.current()
        saved_theme = str(settings.value(ThemeManager.SETTINGS_KEY, 'light'))
        if saved_theme in ThemeManager.THEMES:
            theme = saved_theme
        ThemeManager.set_active(theme)

        # 安全日志（仅内存时间线；登录/导出/回滚等敏感操作记录）
        self.seclog = SecurityLog()

        # 剪贴板残留防护（哈希存档持久化于 QSettings；绝不存明文）
        self.clip_guard = ClipboardGuard()
        self.clip_guard.load_hashes(
            list(QSettings('SecretBook', 'AppSettings')
                 .value('clipboard_hashes', []) or []))
        self._copied_secret_hash = None

        # 防肩窥模式（Ctrl+Shift+H 一键模糊 3 秒）
        self.privacy = PrivacyModeState(duration_sec=3)
        self._privacy_effect = QGraphicsOpacityEffect(self)
        self._privacy_effect.setOpacity(1.0)
        privacy_shortcut = QAction(_t('防肩窥模式'), self)
        privacy_shortcut.setShortcut('Ctrl+Shift+H')
        privacy_shortcut.triggered.connect(self.toggle_privacy_mode)
        self.addAction(privacy_shortcut)
        self._privacy_timer = QTimer(self)
        self._privacy_timer.setSingleShot(True)
        self._privacy_timer.setInterval(int(PrivacyModeState(duration_sec=3).duration * 1000))
        self._privacy_timer.timeout.connect(self.refresh_privacy)

        # 锁屏遮罩（Ctrl+L 手动软锁定：遮内容不销会话，解锁需重验主密码）
        self.lock_state = LockOverlayState()

        # 系统托盘（开关从设置读取，默认关闭）
        self.minimize_to_tray = read_minimize_setting(settings)
        self._force_exit = False
        self.tray = SystemTray(self, self.windowIcon())

    def _setup_lock_overlay(self):
        """遮罩覆盖层挂在中央部件上（setup_ui 建好中央部件后调用）"""
        self.lock_overlay = LockOverlayWidget(self.centralWidget())
        self.lock_overlay.hide()
        self.lock_overlay.unlock_attempted.connect(self._on_unlock_attempted)
        quick_k = QAction(_t('快速搜索'), self)
        quick_k.setShortcut('Ctrl+K')
        quick_k.triggered.connect(self._open_quick_search)
        self.addAction(quick_k)
        lock_shortcut = QAction(_t('锁定屏幕'), self)
        lock_shortcut.setShortcut('Ctrl+L')
        lock_shortcut.triggered.connect(self.engage_lock_overlay)
        self.addAction(lock_shortcut)

    def engage_lock_overlay(self):
        """Ctrl+L：进入遮罩锁定（开关关闭时忽略；幂等）"""
        settings = QSettings('SecretBook', 'AppSettings')
        if not read_enabled_setting(settings):
            self.statusBar().showMessage(_t('锁屏遮罩已在设置中关闭'), 3000)
            return
        if not self.lock_state.engage():
            return
        self.seclog.record('lock_overlay', '手动锁屏（遮罩）')
        self.lock_overlay.engage(self.data_manager.current_user or '')

    def _on_unlock_attempted(self, password: str):
        """遮罩解锁提交：login_user 重验主密码；连续失败升级强制注销"""
        ok = self.data_manager.login_user(
            self.data_manager.current_user or '', password)
        unlocked, escalate = self.lock_state.attempt_unlock(ok)
        if unlocked:
            self.lock_overlay.disengage()
            self.seclog.record('lock_overlay', '遮罩解锁成功')
            self.statusBar().showMessage(_t('已解锁'), 3000)
        elif escalate:
            self.lock_overlay.disengage()
            n = self.lock_state.max_attempts
            self.seclog.record('lock_overlay',
                               _t('连续 {n} 次解锁失败，升级强制注销').replace('{n}', str(n)))
            self.password_handler.force_logout()
        else:
            self.lock_overlay.show_failure(self.lock_state.remaining_attempts())

    def resizeEvent(self, event):
        """窗口缩放时保持遮罩覆盖整个中央部件"""
        super().resizeEvent(event)
        overlay = getattr(self, 'lock_overlay', None)
        if overlay is not None:
            overlay.setGeometry(self.centralWidget().rect())

    def setup_ui(self):
        """设置UI布局"""
        self.setWindowTitle(f' {_t("密码本")} - {self.data_manager.current_user}')

        # 设置窗口图标
        IconManager.set_window_icon(self)

        self.resize(1080, 680)
        self.center_window()

        # 中央部件：SDS 工作台三栏（图标轨 | 列表 | 常驻详情）
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        central_widget.setGraphicsEffect(self._privacy_effect)   # 防肩窥模糊目标

        root = QHBoxLayout(central_widget)
        root.setSpacing(0)
        root.setContentsMargins(0, 0, 0, 0)

        # 左：图标导航轨（56px）
        root.addWidget(self._build_icon_rail())

        # 中：页面栈（条目页 / 健康仪表盘页）
        center = QVBoxLayout()
        center.setSpacing(0)
        center.setContentsMargins(0, 0, 0, 0)
        self.pages = QStackedWidget()
        entry_page = QWidget()
        ep = QVBoxLayout(entry_page)
        ep.setSpacing(0)
        ep.setContentsMargins(0, 0, 0, 0)
        ep.addWidget(self.toolbar)
        ep.addWidget(self.entry_list)
        self.pages.addWidget(entry_page)
        self.pages.addWidget(self.health_dashboard)
        center.addWidget(self.pages, stretch=1)
        root.addLayout(center, stretch=5)

        # 右：常驻详情面板
        root.addWidget(self.detail_panel, stretch=2)

        # 状态栏
        self.setup_status_bar()

        # 锁屏遮罩（中央部件建好后挂载，覆盖其上）
        self._setup_lock_overlay()

    def _build_icon_rail(self) -> QWidget:
        """左侧图标导航轨：logo + 条目/健康/日志（SDS 单色图标）"""
        rail = QWidget()
        rail.setFixedWidth(56)
        rail.setStyleSheet(
            f"background:{design_tokens.tokens(ThemeManager.current())['bg.surface']};"
            f'border-right:1px solid {design_tokens.tokens(ThemeManager.current())["border.subtle"]};')
        v = QVBoxLayout(rail)
        v.setContentsMargins(8, 12, 8, 12)
        v.setSpacing(6)

        logo = QLabel('S')
        logo.setFixedSize(34, 34)
        logo.setAlignment(Qt.AlignCenter)
        pack = design_tokens.tokens(ThemeManager.current())
        logo.setStyleSheet(
            f"background:{pack['accent.base']}; color:{pack['accent.on']};"
            'border-radius:9px; font-weight:800; font-size:15px;')
        v.addWidget(logo, alignment=Qt.AlignHCenter)
        v.addSpacing(10)

        fg = pack['text.secondary']
        entries = [
            ('条目', 'list', True),
            ('健康', 'pulse', False),
            ('日志', 'clock', False),
        ]
        self._rail_buttons = []
        for tip, icon_name, _on in entries:
            b = QPushButton()
            # tip 是逻辑哨兵（tip == '健康' 等比较），界面上显示的 tooltip 单独过表
            b.setToolTip(_t(tip))
            b.setFixedSize(36, 36)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                'QPushButton { border:none; border-radius:9px; background:transparent; }'
                f'QPushButton:hover {{ background:{pack["accent.soft"]}; }}')
            from ui.icons import to_pixmap
            b.setIcon(QIcon(to_pixmap(icon_name, fg)))
            v.addWidget(b, alignment=Qt.AlignHCenter)
            self._rail_buttons.append((b, tip, icon_name))

        # 动作接线：健康=切仪表盘页；日志=对话框
        for b, tip, _n in self._rail_buttons:
            if tip == '健康':
                b.clicked.connect(self._switch_to_dashboard)
            elif tip == '日志':
                b.clicked.connect(self.show_security_log)

        v.addStretch(1)
        return rail

    def set_window_icon(self):
        """设置窗口图标"""
        try:
            # 获取logo文件路径
            current_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            logo_path = os.path.join(current_dir, 'assets', 'logo.svg')

            if os.path.exists(logo_path):
                icon = QIcon(logo_path)
                self.setWindowIcon(icon)
            else:
                # 如果logo文件不存在，使用emoji作为标题
                self.setWindowTitle(f"🔐 {_t('密码本')} - {self.data_manager.current_user}")
        except Exception as e:
            print(f"设置图标失败: {e}")
            # 使用emoji作为备选方案
            self.setWindowTitle(f"🔐 {_t('密码本')} - {self.data_manager.current_user}")

    def setup_status_bar(self):
        """设置状态栏（SDS 令牌驱动）"""
        self.statusBar().showMessage(_t('就绪'))
        t = design_tokens.tokens(ThemeManager.current())
        self.statusBar().setStyleSheet(f"""
            QStatusBar {{
                background-color: {t['bg.canvas']};
                color: {t['text.muted']};
                border-top: 1px solid {t['border.strong']};
                font-family: {t['font.ui']};
                padding: {t['space.2']};
            }}
        """)

    def connect_signals(self):
        """连接信号"""
        # 工具栏信号
        self.toolbar.search_changed.connect(self.entry_list.set_filter)
        self.toolbar.search_changed.connect(lambda _t: self.detail_panel.show_empty())
        self.toolbar.category_changed.connect(self.filter_passwords_by_category)
        self.toolbar.add_clicked.connect(self.password_handler.add_password)
        self.toolbar.refresh_clicked.connect(self.load_passwords)

        # 列表信号（契约与旧表格一致）
        self.entry_list.password_copied.connect(self.show_status_message)
        self.entry_list.password_edit_requested.connect(self.password_handler.edit_password)
        self.entry_list.entry_detail_requested.connect(self.show_entry_detail)
        self.entry_list.password_delete_requested.connect(self.password_handler.delete_password)
        self.entry_list.entry_selected.connect(self.detail_panel.show_entry)

        # 详情面板信号（密码复制走同一防护钩子）
        self.detail_panel.clipboard_password_copied.connect(self.on_password_copied)
        self.detail_panel.status_message.connect(self.show_status_message)
        self.detail_panel.password_edit_requested.connect(self.password_handler.edit_password)
        self.detail_panel.password_delete_requested.connect(self.password_handler.delete_password)

        # 菜单信号
        self.menu_manager.add_password_requested.connect(self.password_handler.add_password)
        self.menu_manager.export_requested.connect(self.import_export_handler.export_passwords)
        self.menu_manager.import_requested.connect(self.import_export_handler.import_passwords)
        self.menu_manager.logout_requested.connect(self.password_handler.logout)
        self.menu_manager.about_requested.connect(self.show_about)
        self.menu_manager.auto_lock_changed.connect(self.session_guard.set_timeout)
        self.menu_manager.health_report_requested.connect(self.show_health_report)
        self.menu_manager.export_csv_requested.connect(self.export_csv_plaintext)
        self.menu_manager.import_keepass_requested.connect(
            self.import_export_handler.import_keepass_csv)
        self.menu_manager.stats_requested.connect(self.show_stats)
        self.menu_manager.seclog_requested.connect(self.show_security_log)
        self.quick_search.password_copied.connect(self.show_status_message)
        self.quick_search.clipboard_password_copied.connect(self.on_password_copied)
        self.quick_search.locate_requested.connect(self._locate_entry)
        QTimer.singleShot(500, self.startup_clipboard_check)

        self.menu_manager.clipboard_clear_changed.connect(self.on_clipboard_clear_setting)
        self.menu_manager.tray_minimize_changed.connect(self.on_tray_minimize_setting)
        self.menu_manager.theme_changed.connect(self.on_theme_changed)
        self.menu_manager.language_changed.connect(self.on_language_changed)

        # 处理器信号
        self.password_handler.passwords_updated.connect(self.load_passwords)
        self.password_handler.status_message.connect(self.show_status_message)

    def apply_styles(self):
        """应用样式（含三栏结构的主题化重渲染）"""
        self.setStyleSheet(StyleManager.get_main_window_style())
        self._refresh_icon_rail()
        self.entry_list.refilter()   # 行内令牌色随主题重绘
        current = self.entry_list.current_entry()
        if current is not None:
            self.detail_panel.show_entry(current)
        else:
            self.detail_panel.show_empty()

    def _refresh_icon_rail(self):
        """图标轨换装：底色/描边/图标色重渲染（SDS 令牌）"""
        if not hasattr(self, '_rail_buttons'):
            return   # setup_ui 之前调用（构造早期）安全跳过
        pack = design_tokens.tokens(ThemeManager.current())
        rail = self._rail_buttons[0][0].parentWidget()
        rail.setStyleSheet(
            f"background:{pack['bg.surface']};"
            f'border-right:1px solid {pack["border.subtle"]};')
        from ui.icons import to_pixmap
        for b, _tip, icon_name in self._rail_buttons:
            b.setIcon(QIcon(to_pixmap(icon_name, pack['text.secondary'])))

    def _switch_to_dashboard(self):
        """轨道「健康」→ 切到仪表盘页并用最新数据重绘"""
        self.health_dashboard.rebuild(self.passwords)
        self.pages.setCurrentWidget(self.health_dashboard)

    def _switch_to_entries(self):
        self.pages.setCurrentIndex(0)

    def _locate_entry(self, entry: dict):
        """快速搜索「定位」：回条目页并选中目标"""
        self._switch_to_entries()
        target_id = entry.get('id')
        for row in range(self.entry_list.count()):
            item = self.entry_list.item(row)
            data = item.data(Qt.UserRole)
            if data and data.get('id') == target_id:
                self.entry_list.setCurrentRow(row)
                break

    def _open_quick_search(self):
        """Ctrl+K：聚焦搜索浮层"""
        self.quick_search.open_with(self.passwords)

    def load_passwords(self):
        """加载密码列表"""
        self.passwords = self.data_manager.get_user_passwords()
        self.entry_list.update_data(self.passwords)
        self.detail_panel.show_empty()
        self.health_dashboard.rebuild(self.passwords)
        self.statusBar().showMessage(_t('共 {n} 条密码记录').replace('{n}', str(len(self.passwords))))

        # 更新分类列表
        categories = list({pwd.get('category', '') for pwd in self.passwords if pwd.get('category')})
        self.toolbar.update_categories(categories)

    def filter_passwords(self, search_text=None):
        """过滤密码"""
        if search_text is None:
            search_text = self.toolbar.get_search_text()

        selected_category = self.toolbar.get_selected_category()

        filtered_passwords = self.passwords

        # 按分类筛选
        if selected_category:
            if selected_category == '未分类':
                filtered_passwords = [pwd for pwd in filtered_passwords if not pwd.get('category')]
            else:
                filtered_passwords = [pwd for pwd in filtered_passwords if pwd.get('category') == selected_category]

        # 按搜索文本筛选
        if search_text:
            search_text = search_text.lower()
            filtered_passwords = [
                pwd for pwd in filtered_passwords
                if (search_text in pwd.get('website', '').lower() or
                    search_text in pwd.get('username', '').lower() or
                    search_text in pwd.get('notes', '').lower() or
                    search_text in pwd.get('category', '').lower())
            ]

        self.entry_list.update_data(filtered_passwords)
        self.detail_panel.show_empty()
        self.statusBar().showMessage(_t('显示 {n} 条记录').replace('{n}', str(len(filtered_passwords))))

    def filter_passwords_by_category(self, category):
        """按分类筛选密码"""
        self.filter_passwords()

    def show_status_message(self, message, timeout=2000):
        """显示状态消息"""
        self.statusBar().showMessage(message, timeout)

    def show_health_report(self):
        """展示密码健康报告"""
        dialog = HealthReportDialog(self.passwords, self)
        dialog.exec()

    def show_entry_detail(self, entry: dict):
        """双击条目：展示只读详情"""
        dialog = EntryDetailDialog(entry, self)
        dialog.exec()

    def toggle_privacy_mode(self):
        """防肩窥切换：激活时窗口整体降不透明度到接近全隐"""
        if self.privacy.is_active():
            self.privacy.deactivate()
        else:
            self.privacy.activate()
            self._privacy_timer.start()
        self.refresh_privacy()

    def refresh_privacy(self):
        """按状态机刷新模糊效果（Qt 层订阅状态机输出）"""
        if self.privacy.is_active():
            self._privacy_effect.setOpacity(0.03)
            remaining = self.privacy.remaining_sec()
            self.statusBar().showMessage(_t('防肩窥模式中…{s}s').replace('{s}', f'{remaining:.0f}'), 1000)
            self._privacy_timer.start()
        else:
            self._privacy_effect.setOpacity(1.0)
            self._privacy_effect = QGraphicsOpacityEffect(self)
            self.centralWidget().setGraphicsEffect(self._privacy_effect)

    def show_stats(self):
        """展示密码库统计卡片"""
        self.seclog.record('stats_viewed', '查看密码库统计')
        dialog = StatsDialog(self.passwords, self)
        dialog.exec()
        self.seclog.record('stats_viewed', '查看密码库统计')
        dialog = StatsDialog(self.passwords, self)
        dialog.exec()

    def show_security_log(self):
        """展示安全日志时间线"""
        dialog = SecurityLogDialog(self.seclog, self)
        dialog.exec()

    def startup_clipboard_check(self):
        """启动后检测剪贴板是否残留上次会话复制的密码（哈希比对，不读明文存档）"""
        try:
            from PySide6.QtWidgets import QApplication
            text = QApplication.clipboard().text()
        except Exception:
            return
        if self.clip_guard.is_sensitive(text):
            reply = QMessageBox.question(
                self, _t('剪贴板安全提醒'),
                _t('检测到剪贴板中可能残留上次复制的密码。\n\n是否立即清除剪贴板？'),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if reply == QMessageBox.Yes:
                QApplication.clipboard().clear()
                self.statusBar().showMessage(_t('剪贴板已清除'), 3000)
        # 恢复存档同步（guard 在启动时已从 QSettings 载入）

    def on_password_copied_with_hash(self, password: str):
        """复制密码：记录哈希存档（QSettings）+ 启动 30s 自动清空倒计时"""
        if self.clipboard_clear_enabled:
            h = self.clip_guard.record_copied(password)
            QSettings('SecretBook', 'AppSettings').setValue(
                'clipboard_hashes', self.clip_guard.export_hashes())
            self._copied_secret_hash = h
            self._clipboard_clear_timer.start()

    def export_csv_plaintext(self):
        """导出明文 CSV：强警告三重确认 → 文件对话框 → 写盘"""
        if not self.passwords:
            QMessageBox.information(self, _t('提示'), _t('没有密码数据可以导出'))
            return
        warning = CsvWarningDialog(self.passwords, self)
        if warning.exec() != CsvWarningDialog.Accepted:
            return

        from PySide6.QtWidgets import QFileDialog
        file_path, _ = QFileDialog.getSaveFileName(
            self, '导出明文 CSV', '密码导出_明文.csv',
            'CSV 文件 (*.csv);;所有文件 (*)')
        if not file_path:
            return
        try:
            export_to_csv_file(self.passwords, file_path, confirm_plaintext=True)
            self.seclog.record('csv_plaintext_export', f'导出明文 CSV：{file_path}',
                               count=len(self.passwords))
        except OSError as e:
            QMessageBox.critical(self, _t('导出失败'), f'{_t("写文件失败")}：{e}')
            return
        QMessageBox.warning(
            self, '导出完成',
            f'已导出 {len(self.passwords)} 条到：\n{file_path}\n\n'
            '该文件为完全明文，任何能读取它的程序都能拿到你的全部密码。\n'
            '用完后请立即安全删除。')

    def on_password_copied(self, password: str):
        """密码被复制：开启/重置 30 秒自动清空倒计时"""
        if not self.clipboard_clear_enabled:
            return
        self._copied_secret = password
        self._clipboard_clear_timer.start()

    def on_theme_changed(self, theme: str):
        """主题切换：保存并即时换装（SDS app 级全局样式，无需重启）"""
        ThemeManager.set_active(theme)
        QSettings('SecretBook', 'AppSettings').setValue(
            ThemeManager.SETTINGS_KEY, theme)
        ThemeManager.apply_to_app(QApplication.instance())
        self.apply_styles()   # 主窗口组件级样式跟随新主题重渲染
        self.statusBar().showMessage(
            _t('主题已切换为「{theme}」').replace('{theme}', _t('深色') if theme == 'dark' else _t('浅色')), 3000)

    def on_tray_minimize_setting(self, enabled: int):
        """托盘最小化开关热更新"""
        self.minimize_to_tray = bool(enabled)

    def on_clipboard_clear_setting(self, enabled: int):
        """设置开关切换：关闭时停止倒计时并清除待清空记录"""
        self.clipboard_clear_enabled = bool(enabled)
        if not enabled:
            self._clipboard_clear_timer.stop()
            self._copied_secret = None

    def on_language_changed(self, lang: str):
        """语言切换：重建菜单栏（菜单文案全走 t()，重建即重刷）并提示"""
        self.menu_manager.retranslate_menus(self.menuBar())
        overlay = getattr(self, 'lock_overlay', None)
        if overlay is not None:
            overlay.retranslate()
        self.statusBar().showMessage(
            'Language switched to ' + ('English' if lang == 'en' else '中文'), 3000)

    def _clear_copied_clipboard(self):
        """30 秒到点：仅当剪贴板仍是被复制的密码（未被用户改写）才清除"""
        current = QApplication.clipboard().text()
        if self._copied_secret and current == self._copied_secret:
            QApplication.clipboard().clear()
            self.statusBar().showMessage(_t('剪贴板中的密码已自动清除'), 3000)
        self._copied_secret = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """应用级活动监听：鼠标/键盘/滚轮/窗口激活都会重置空闲计时"""
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseMove,
                            QEvent.KeyPress, QEvent.KeyRelease,
                            QEvent.Wheel, QEvent.WindowActivate):
            self.session_guard.note_activity()
        return super().eventFilter(watched, event)

    def force_lock(self):
        """空闲超时触发：提示后强制回登录界面"""
        self.seclog.record('auto_lock', '空闲超时自动锁定')
        self.session_guard.stop()
        self.statusBar().showMessage(_t('长时间无操作，已自动锁定'), 3000)
        self.password_handler.force_logout()

    def closeEvent(self, event):
        """窗口关闭：托盘开启且非强制退出时隐藏到托盘，否则真正退出"""
        if (should_minimize_to_tray(not self._force_exit, self.minimize_to_tray)
                and self.tray.isVisible()):
            event.ignore()
            self.hide()
            self.tray.setToolTip(f'{_t("密码本")} - {self.data_manager.current_user}')
            self.tray.showMessage(
                _t('密码本仍在运行'),
                _t('已最小化到系统托盘，双击托盘图标即可还原'),
                QSystemTrayIcon.MessageIcon.Information, 3000)
            return

        self.session_guard.stop()
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)

    def show_about(self):
        """显示关于对话框"""
        QMessageBox.about(
            self, _t('关于密码本'),
            f'{_t("密码本")} v{app_version()}\n\n'
            f'{_t("一个简单安全的密码管理工具")}\n\n'
            f'{_t("功能特点：")}\n'
            f'• {_t("本地加密存储")}\n'
            f'• {_t("用户账户管理")}\n'
            f'• {_t("密码安全查看")}\n'
            f'• {_t("一键复制功能")}\n'
            f'• {_t("搜索过滤功能")}\n\n'
            f'{_t("开发：Python + PySide6")}'
        )

    def center_window(self):
        """将窗口居中显示"""
        screen = QApplication.primaryScreen().geometry()
        size = self.geometry()
        self.move(
            (screen.width() - size.width()) // 2,
            (screen.height() - size.height()) // 2
        )
