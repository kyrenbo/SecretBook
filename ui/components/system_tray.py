"""系统托盘组件：QSystemTrayIcon 封装（最小化/还原/退出菜单）。

职责边界：
- 本组件只管托盘图标与菜单交互，不做任何业务判断
- 是否最小化到托盘由 main_window 结合 utils/tray_policy 判定后调用 hide()
"""

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class SystemTray(QSystemTrayIcon):
    """托盘图标：左键单击还原主窗口，菜单含「显示主窗口 / 退出」"""

    def __init__(self, main_window, icon: QIcon):
        super().__init__(icon, main_window)
        self.main_window = main_window
        self.setToolTip('密码本 - 最小化到托盘')
        self._setup_menu()
        self.activated.connect(self._on_activated)

    def _setup_menu(self):
        menu = QMenu()
        self.setContextMenu(menu)

        show_action = QAction('显示主窗口', menu)
        show_action.triggered.connect(self.restore_window)
        menu.addAction(show_action)

        menu.addSeparator()

        exit_action = QAction('退出', menu)
        # 退出走主窗口的强制退出路径：绕过托盘拦截直接关闭
        exit_action.triggered.connect(self._real_exit)
        menu.addAction(exit_action)

    def _on_activated(self, reason):
        # 左键单击（Windows 的 Trigger）还原主窗口
        if reason == QSystemTrayIcon.Trigger:
            self.restore_window()

    def restore_window(self):
        """从托盘还原主窗口"""
        self.main_window.showNormal()
        self.main_window.activateWindow()
        self.main_window.raise_()
        self.setToolTip(f'密码本 - {self.main_window.data_manager.current_user}')

    def _real_exit(self):
        """托盘菜单退出：标记真正退出后关闭窗口（绕过 closeEvent 的托盘拦截）"""
        self.main_window._force_exit = True
        self.hide()
        self.main_window.close()
