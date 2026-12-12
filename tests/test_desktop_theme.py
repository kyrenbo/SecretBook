"""桌面主题的 Qt 级守口（离屏渲染；CI 不装 PySide6 时整套 skip）。

tests/test_design_system.py 只断言 QSS 的字符串形态。它曾经全绿，而 Qt 实际
解析失败、把整张应用样式表静默丢弃——全局主题因此从未生效过。
这里不看字符串，看 Qt 真正画出来的像素。
"""
import os

import pytest

# 必须在导入 Qt 之前设置
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

QtWidgets = pytest.importorskip('PySide6.QtWidgets', reason='桌面主题测试需要 PySide6')

THEMES = ('light', 'dark')


@pytest.fixture(scope='module')
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(scope='module', autouse=True)
def isolated_settings(app, tmp_path_factory):
    """QSettings 指到临时目录：主窗口启动时读主题、切主题时写回——不碰用户的真实设置"""
    from PySide6.QtCore import QSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      str(tmp_path_factory.mktemp('qsettings')))
    yield


@pytest.fixture
def qt_messages(app):
    """收集用例期间 Qt 的诊断输出（样式表解析失败只以这种方式报出来）"""
    from PySide6.QtCore import qInstallMessageHandler
    seen = []
    previous = qInstallMessageHandler(lambda _mode, _ctx, msg: seen.append(msg))
    yield seen
    qInstallMessageHandler(previous)


@pytest.fixture
def restore_theme(app):
    from utils.styles import ThemeManager
    original = ThemeManager.current()
    yield
    ThemeManager.set_active(original)
    app.setStyleSheet('')


def pump(app, rounds=3):
    """转事件循环直到界面稳定——样式表解析与控件抛光都发生在这期间"""
    from PySide6.QtCore import QEvent
    for _ in range(rounds):
        app.processEvents()
        # deleteLater() 的控件只在处理 DeferredDelete 时消失
        app.sendPostedEvents(None, QEvent.DeferredDelete)


def center_color(image, widget) -> str:
    """控件中心的像素色（高 DPI 下截图分辨率是逻辑尺寸的 devicePixelRatio 倍）"""
    center = widget.geometry().center()   # 子控件坐标以宿主左上角为原点
    ratio = image.devicePixelRatio()
    return image.pixelColor(round(center.x() * ratio), round(center.y() * ratio)).name()


def paint(app, app_qss, *widgets) -> list:
    """应用样式表，把若干控件放进宿主里显示；返回各控件中心像素色（按传入顺序）

    宿主一关闭，里面的子控件就被 Qt 销毁——像素必须在宿主存活期间取完。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    host = QWidget()
    column = QVBoxLayout(host)
    column.setContentsMargins(24, 24, 24, 24)
    column.setSpacing(12)
    for widget in widgets:
        widget.setFixedSize(160, 44)
        column.addWidget(widget)
    app.setStyleSheet(app_qss)
    host.show()
    pump(app)
    image = host.grab().toImage()
    colors = [center_color(image, widget) for widget in widgets]
    host.close()
    return colors


def parse_errors(messages) -> list:
    return [m for m in messages if 'could not parse' in m.lower()]


class TestGlobalQssInQt:
    """全局样式表必须被 Qt 解析，并把主题令牌真正画到控件上"""

    @pytest.mark.parametrize('theme', THEMES)
    def test_controls_are_painted_with_theme_tokens(self, app, restore_theme, theme):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLineEdit, QPushButton

        from utils import design_tokens
        from utils.qss_builder import global_qss

        pack = design_tokens.tokens(theme)
        field = QLineEdit()
        field.setFocusPolicy(Qt.NoFocus)   # 聚焦态另有一条规则（input.bg.focus）
        button = QPushButton()
        field_color, button_color = paint(app, global_qss(theme), field, button)

        assert field_color == pack['input.bg']
        assert button_color == pack['bg.raised']

    @pytest.mark.parametrize('theme', THEMES)
    def test_component_buttons_are_painted_with_their_tokens(self, app, restore_theme, theme):
        from PySide6.QtWidgets import QPushButton

        from utils import design_tokens
        from utils.qss_builder import danger_button_qss, global_qss, primary_button_qss

        pack = design_tokens.tokens(theme)
        expectations = ((primary_button_qss, pack['accent.base']),
                        (danger_button_qss, pack['status.danger']))
        for component_qss, expected in expectations:
            button = QPushButton()
            # 与用法一致：组件级样式挂在按钮自己身上，叠在全局样式之上
            button.setStyleSheet(component_qss(theme))
            button_color, = paint(app, global_qss(theme), button)
            assert button_color == expected

    def test_switching_theme_restyles_controls(self, app, restore_theme):
        """来回切换主题后，控件必须跟着换色

        回归点：切换后应用样式表解析失败时，Qt 退回无样式——控件停在原生配色上。
        """
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLineEdit, QPushButton

        from utils import design_tokens
        from utils.qss_builder import global_qss

        for theme in ('light', 'dark', 'light'):
            pack = design_tokens.tokens(theme)
            field = QLineEdit()
            field.setFocusPolicy(Qt.NoFocus)
            field_color, button_color = paint(app, global_qss(theme), field, QPushButton())
            assert field_color == pack['input.bg'], theme
            assert button_color == pack['bg.raised'], theme


class TestDesktopRendersCleanly:
    """主窗口与全部对话框在两套主题下都能构建、显示，且 Qt 不报样式表解析失败"""

    def _theme_setting(self):
        from PySide6.QtCore import QSettings
        return QSettings('SecretBook', 'AppSettings')

    @pytest.mark.parametrize('theme', THEMES)
    def test_main_window_and_dialogs_parse_clean(self, app, restore_theme,
                                                 qt_messages, tmp_path, theme):

        from ui.csv_warning_dialog import CsvWarningDialog
        from ui.detail_dialog import EntryDetailDialog
        from ui.health_dialog import HealthReportDialog
        from ui.login_dialog import LoginDialog
        from ui.main_window import MainWindow
        from ui.password_dialog import PasswordDialog, PasswordGeneratorDialog
        from ui.security_log_dialog import SecurityLogDialog
        from ui.stats_dialog import StatsDialog
        from utils.data_manager import DataManager
        from utils.security_log import SecurityLog
        from utils.styles import ThemeManager

        # 主窗口启动时从 QSettings 读回主题——像真实应用一样先把它存下来
        self._theme_setting().setValue(ThemeManager.SETTINGS_KEY, theme)
        ThemeManager.set_active(theme)
        ThemeManager.apply_to_app(app)

        data_dir = tmp_path / 'vault'
        dm = DataManager(data_dir=str(data_dir))
        dm.register_user('demo', 'Str0ng!Pass')
        dm.login_user('demo', 'Str0ng!Pass')
        dm.save_password({'website': 'GitHub', 'username': 'kyrenbo',
                          'password': 'Tr0ub4dor&3-xK9!pQw', 'url': 'https://github.com',
                          'category': '工作', 'totp_secret': 'JBSWY3DPEHPK3PXP',
                          'notes': '主力账号', 'strength_score': 100})
        dm.save_password({'website': '微博', 'username': '@ren', 'password': '123',
                          'url': '', 'category': '社交', 'totp_secret': '',
                          'notes': '', 'strength_score': 25})
        passwords = dm.get_user_passwords()

        windows = [LoginDialog(dm)]
        main = MainWindow(dm)
        main.resize(1080, 680)
        main.entry_list.setCurrentRow(0)
        windows.append(main)
        windows += [
            HealthReportDialog(passwords),
            StatsDialog(passwords),
            SecurityLogDialog(SecurityLog()),
            PasswordDialog(password_data=None, data_manager=dm),
            PasswordDialog(password_data=dict(passwords[0]), data_manager=dm),
            PasswordGeneratorDialog(),
            CsvWarningDialog(passwords),
            EntryDetailDialog(dict(passwords[0])),
        ]
        for window in windows:
            window.show()
            pump(app)
            window.grab()
            if window is not main:
                window.close()

        other = 'light' if theme == 'dark' else 'dark'
        main.on_theme_changed(other)      # 运行时换装：用户在菜单里切主题走的路径
        pump(app)
        main.on_theme_changed(theme)
        pump(app)

        main.close()
        pump(app)
        assert parse_errors(qt_messages) == []

    @pytest.mark.parametrize('theme', THEMES)
    def test_icon_rail_follows_theme(self, app, restore_theme, tmp_path, theme):
        """图标轨等自带背景的部件必须取当前主题的令牌（不能停在某一主题的配色上）"""
        from ui.main_window import MainWindow
        from utils import design_tokens
        from utils.data_manager import DataManager
        from utils.styles import ThemeManager

        self._theme_setting().setValue(ThemeManager.SETTINGS_KEY, theme)
        ThemeManager.set_active(theme)
        ThemeManager.apply_to_app(app)
        dm = DataManager(data_dir=str(tmp_path / 'vault'))
        dm.register_user('demo', 'Str0ng!Pass')
        dm.login_user('demo', 'Str0ng!Pass')
        main = MainWindow(dm)
        main.show()
        pump(app)

        rail = main._rail_buttons[0][0].parentWidget()
        image = rail.grab().toImage()
        painted = image.pixelColor(image.width() // 2, image.height() // 2).name()
        main.close()
        pump(app)
        assert painted == design_tokens.tokens(theme)['bg.surface']
