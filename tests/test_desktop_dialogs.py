"""桌面对话框的 Qt 级测试（离屏渲染）。

CI 不装 PySide6——整套 skip；本地真验证。覆盖的都是桌面版复盘时实测确认的问题：
- 健康报告的泄露检查同步跑在 GUI 线程（每个前缀约 1 秒，50 条密码 = 50 秒未响应）
- 安全日志对话框的「清空日志」重跑 setup_ui()：对话框已有布局，Qt 拒绝再挂一个，
  内存清了界面不刷
- 手动锁屏事件在日志里显示英文原名 lock_overlay
- 写死尺寸的对话框装不下自己的内容（TestDialogLayouts）：全局主题生效后控件有了
  最小高度与内边距，密码生成器的字符集选项被整段裁掉、添加密码表单的按钮压住备注框
"""
import gc
import os
import threading
import time

import pytest

# 必须在导入 Qt 之前设置
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

QtWidgets = pytest.importorskip('PySide6.QtWidgets', reason='桌面 UI 测试需要 PySide6')
QtCore = pytest.importorskip('PySide6.QtCore', reason='桌面 UI 测试需要 PySide6')
QtGui = pytest.importorskip('PySide6.QtGui', reason='桌面 UI 测试需要 PySide6')

PASSWORDS = [
    {'id': 1, 'website': 'GitHub', 'username': 'a', 'password': 'Str0ng!Passw0rd#2026',
     'totp_secret': '', 'notes': '', 'updated_at': '2026-12-01', 'created_at': '2026-12-01'},
    {'id': 2, 'website': '微博', 'username': 'b', 'password': '123',
     'totp_secret': '', 'notes': '', 'updated_at': '2026-12-01', 'created_at': '2026-12-01'},
]
# RFC 6238 附录 B 的样例向量（公开测试数据，不是真实密钥）
TOTP_SECRET = 'JBSWY3DPEHPK3PXP'


@pytest.fixture(scope='module')
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def spin(app, predicate, timeout=5.0):
    """转事件循环直到条件满足——后台结果经排队连接回到主线程"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def labels(dialog):
    return [lbl.text() for lbl in dialog.findChildren(QtWidgets.QLabel)]


def settle(app, rounds=3):
    """转事件循环直到布局与延迟删除都处理完"""
    for _ in range(rounds):
        app.processEvents()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.fixture
def larger_font(app):
    """把界面字体调大几号，模拟真实平台 / 高 DPI 下更大的控件尺寸。

    离屏平台没有字体文件，文字度量偏小——写死尺寸的对话框在这里恰好装得下内容，
    复现不出真实平台上被裁掉的样子。
    """
    original = app.font()
    point_size = original.pointSizeF()
    app.setFont(QtGui.QFont(original.family(), (point_size if point_size > 0 else 9) + 4))
    yield
    app.setFont(original)


class TestHealthDialogHibp:
    def _dialog(self, monkeypatch, behaviour):
        """behaviour(on_progress) 在后台线程里执行；返回泄露检查结果或抛异常"""
        import ui.health_dialog as hd
        started, finished = threading.Event(), threading.Event()

        def fake_bulk(passwords, on_progress=None):
            started.set()
            try:
                return behaviour(on_progress, len(passwords))
            finally:
                finished.set()

        monkeypatch.setattr(hd, 'check_passwords_bulk', fake_bulk)
        dialog = hd.HealthReportDialog(PASSWORDS)
        return dialog, dialog._hibp_btn, started, finished

    def test_check_does_not_block_gui_thread(self, app, monkeypatch):
        release = threading.Event()

        def slow(_progress, _n):
            release.wait(5)          # 模拟慢网络：不点击返回就卡着
            return {'checked': 2, 'pwned': [], 'requests': 2, 'error': None}

        dialog, btn, started, finished = self._dialog(monkeypatch, slow)
        click_at = time.time()
        btn.click()
        click_cost = time.time() - click_at
        assert click_cost < 0.5, f'点击耗时 {click_cost:.2f}s——联网检查仍跑在 GUI 线程'
        assert started.is_set()
        assert not btn.isEnabled() and btn.text() == '检查中…'

        release.set()
        assert spin(app, finished.is_set) and spin(app, lambda: dialog._hibp_task is None)
        assert any('泄露检查完成' in text for text in labels(dialog))
        assert dialog._hibp_btn is None        # 按钮被结果行取代
        dialog.close()

    def test_progress_updates_button_text(self, app, monkeypatch):
        reported, release = threading.Event(), threading.Event()

        def work(progress, n):
            progress(1, 2)
            progress(2, 2)
            reported.set()
            release.wait(5)
            return {'checked': n, 'pwned': [], 'requests': 2, 'error': None}

        dialog, btn, _started, _finished = self._dialog(monkeypatch, work)
        btn.click()
        assert spin(app, lambda: btn.text() == '检查中… 2/2')
        release.set()
        assert spin(app, lambda: dialog._hibp_task is None)
        dialog.close()

    def test_pwned_sites_are_listed(self, app, monkeypatch):
        def work(_progress, n):
            return {'checked': n, 'requests': 2, 'error': None,
                    'pwned': [{'website': '微博', 'count': 9999999}]}

        dialog, btn, _started, _finished = self._dialog(monkeypatch, work)
        btn.click()
        assert spin(app, lambda: dialog._hibp_task is None)   # 结果行已替换按钮
        text = '\n'.join(labels(dialog))
        # 只报「发现 1 条」不可操作——命中的站点与出现次数要列出来
        assert '微博' in text and '9,999,999' in text
        dialog.close()

    def test_network_error_shows_message_and_allows_retry(self, app, monkeypatch):
        calls = []

        def down(_progress, n):
            calls.append(1)
            return {'checked': n, 'pwned': [], 'requests': 0, 'error': '网络不可得: timeout'}

        dialog, btn, _started, _finished = self._dialog(monkeypatch, down)
        btn.click()
        assert spin(app, lambda: btn.isEnabled())
        assert '网络不可得' in btn.text()
        assert dialog._hibp_task is None
        btn.click()                   # 可以重试（此前异常路径按钮永久禁用）
        assert spin(app, lambda: len(calls) == 2)
        assert spin(app, lambda: btn.isEnabled())
        dialog.close()

    def test_task_exception_is_reported(self, app, monkeypatch):
        def boom(_progress, _n):
            raise ValueError('boom')

        dialog, btn, _started, _finished = self._dialog(monkeypatch, boom)
        btn.click()
        assert spin(app, lambda: btn.isEnabled())
        assert '检查失败' in btn.text() and 'boom' in btn.text()
        dialog.close()

    def test_closing_dialog_mid_check_survives_result(self, app, monkeypatch):
        """对话框在检查完成前被关掉：迟到的结果不能调到已删除的对象上（QThread 方案的崩溃点）"""
        release = threading.Event()

        def slow(_progress, n):
            release.wait(5)
            return {'checked': n, 'pwned': [], 'requests': 2, 'error': None}

        dialog, btn, started, finished = self._dialog(monkeypatch, slow)
        btn.click()
        assert spin(app, started.is_set)
        dialog.close()
        dialog.deleteLater()
        del dialog, btn
        app.processEvents()
        gc.collect()
        release.set()
        assert spin(app, finished.is_set)
        for _ in range(20):          # 让排队的信号投递完
            app.processEvents()
            time.sleep(0.01)
        # 进程还活着、没有「Internal C++ object already deleted」就是通过

    def test_website_markup_is_escaped(self, app):
        import ui.health_dialog as hd
        evil = [{'id': 3, 'website': '<img src="http://evil/x.png">', 'username': 'u',
                 'password': '123', 'totp_secret': '', 'notes': '',
                 'updated_at': '2026-12-01', 'created_at': '2026-12-01'}]
        dialog = hd.HealthReportDialog(evil)
        # QLabel 会把富文本当 HTML 渲染——站点名里的标记必须转义，否则是远程图片信标
        assert any('&lt;img' in text for text in labels(dialog))
        assert not any('<img src="http://evil' in text for text in labels(dialog))
        dialog.close()


class TestSecurityLogDialog:
    def _dialog(self, seclog):
        from ui.security_log_dialog import SecurityLogDialog
        return SecurityLogDialog(seclog)

    def test_clear_log_refreshes_view(self, app):
        """「清空日志」此前重跑 setup_ui()：对话框已有布局，Qt 拒绝再挂——内存清了界面不刷"""
        from utils.security_log import SecurityLog
        log = SecurityLog()
        log.record('login_success', '登录成功')
        log.record('csv_plaintext_export', '导出 3 条明文 CSV', user='alice')
        dialog = self._dialog(log)
        assert sum('明文 CSV 导出' in text for text in labels(dialog)) == 1

        clear = next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == '清空日志')
        clear.click()
        app.processEvents()
        texts = labels(dialog)
        assert any('暂无安全事件记录' in text for text in texts)
        assert not any('明文 CSV 导出' in text for text in texts)
        assert dialog.layout() is not None and dialog.layout().count() == 4, '界面被重复构建了'
        dialog.close()

    def test_manual_lock_event_has_chinese_label(self, app):
        from utils.security_log import SecurityLog
        log = SecurityLog()
        log.record('lock_overlay', '手动锁屏（遮罩）', user='alice')
        log.record('delete_entry', '删除条目 id=7', user='alice')
        log.record('export_denied', '确认词错误，明文导出被拒绝', user='alice')
        texts = labels(self._dialog(log))
        joined = '\n'.join(texts)
        for label in ('锁屏', '删除条目', '导出被拒绝'):
            assert label in joined, f'事件缺中文标签: {label}'
        assert 'lock_overlay' not in joined and 'delete_entry' not in joined

    def test_detail_markup_is_escaped(self, app):
        from utils.security_log import SecurityLog
        log = SecurityLog()
        log.record('login_failure', '登录失败 <b>evil</b> & <img src=x>', user='a')
        texts = labels(self._dialog(log))
        assert any('&lt;b&gt;evil&lt;/b&gt;' in text for text in texts)
        assert not any('<b>evil</b>' in text for text in texts)


class TestDialogLayouts:
    """对话框在真实布局下的守口——把窗口真正排一遍再量。

    全局主题生效后控件有了最小高度与内边距：写死尺寸的对话框装不下自己的内容，
    宽度写死的按钮画不下自己的文字。截图上看着像坏了不算数，这里量的是几何。
    """

    def _show(self, app, widget):
        widget.show()
        settle(app)
        return widget

    def _assert_inside(self, dialog, widgets):
        """每个控件都完整落在对话框范围内"""
        outside = []
        for widget in widgets:
            if widget.isHidden():
                continue
            rect = QtCore.QRect(widget.mapTo(dialog, QtCore.QPoint(0, 0)), widget.size())
            if not dialog.rect().contains(rect):
                outside.append((type(widget).__name__, rect.getRect()))
        assert not outside, f'控件超出对话框 {dialog.rect().getRect()}: {outside}'

    def _assert_not_squeezed(self, widgets):
        """控件没被布局压到小于自己的最小尺寸（空间不够时布局会硬挤）"""
        squeezed = []
        for widget in widgets:
            need = widget.minimumSizeHint()
            if widget.width() < need.width() or widget.height() < need.height():
                squeezed.append((type(widget).__name__, (widget.width(), widget.height()),
                                 (need.width(), need.height())))
        assert not squeezed, f'控件被压得小于最小尺寸: {squeezed}'

    def _assert_button_text_fits(self, dialog):
        """按钮至少要有画出自己文字所需的宽度（次级按钮自带左右内边距）"""
        squeezed = []
        for button in dialog.findChildren(QtWidgets.QPushButton):
            if button.isHidden() or not button.text():
                continue
            needed = button.minimumSizeHint().width()
            if button.width() < needed:
                squeezed.append((button.text(), button.width(), needed))
        assert not squeezed, f'按钮窄得画不下自己的文字: {squeezed}'

    def test_generator_shows_every_option(self, app, larger_font):
        from ui.password_dialog import PasswordGeneratorDialog
        dialog = self._show(app, PasswordGeneratorDialog())
        options = dialog.findChildren(QtWidgets.QCheckBox)
        assert len(options) == 5
        self._assert_inside(dialog, [*options, dialog.history_combo, dialog.use_btn,
                                     dialog.regenerate_btn, dialog.cancel_btn])
        self._assert_not_squeezed(options)
        # emoji 在部分字体下没有字形，是个空方块——图标按钮必须真带图标
        assert not dialog.toggle_btn.icon().isNull()
        assert not dialog.history_clear_btn.icon().isNull()
        dialog.close()

    @pytest.mark.parametrize('editing', [False, True], ids=['add', 'edit'])
    def test_password_form_keeps_each_label_beside_its_field(self, app, editing):
        """「两步验证密钥」的输入框曾被挪到表单末尾，标签孤零零留在原行"""
        from ui.password_dialog import PasswordDialog
        data = dict(PASSWORDS[0]) if editing else None
        dialog = self._show(app, PasswordDialog(password_data=data))
        grid = dialog._form
        for field, caption in ((dialog.website_edit, '网站/应用'),
                               (dialog.category_combo, '分类'),
                               (dialog.username_edit, '账号'),
                               (dialog.password_edit.parentWidget(), '密码'),   # 输入框 + 两个按钮
                               (dialog.totp_edit, '两步验证密钥'),
                               (dialog.url_edit, '网址'),
                               (dialog.notes_edit, '备注')):
            row, column, _, _ = grid.getItemPosition(grid.indexOf(field))
            assert column == 1, caption
            label_item = grid.itemAtPosition(row, 0)
            assert label_item is not None, f'{caption} 这一行的标签列是空的'
            assert caption in label_item.widget().text(), caption
        dialog.close()

    def test_password_dialog_grows_with_its_content(self, app, larger_font):
        """对话框高度要跟随内容。写死的 460×640 在正常字体度量下就装不下表单：
        底部按钮压在备注框上；字体再大一点，字段直接被挤出窗口"""
        from ui.password_dialog import PasswordDialog
        dialog = self._show(app, PasswordDialog(password_data=dict(PASSWORDS[0])))
        fields = [dialog.website_edit, dialog.category_combo, dialog.username_edit,
                  dialog.password_edit, dialog.totp_edit, dialog.url_edit,
                  dialog.notes_edit, dialog.save_btn, dialog.cancel_btn]
        self._assert_inside(dialog, [*fields, dialog.show_pwd_btn, dialog.gen_pwd_btn])
        self._assert_not_squeezed(fields)
        notes = QtCore.QRect(dialog.notes_edit.mapTo(dialog, QtCore.QPoint(0, 0)),
                             dialog.notes_edit.size())
        for button in (dialog.save_btn, dialog.cancel_btn):
            box = QtCore.QRect(button.mapTo(dialog, QtCore.QPoint(0, 0)), button.size())
            assert not notes.intersects(box), f'{button.text()} 压住了备注框'
        self._assert_button_text_fits(dialog)
        assert not dialog.show_pwd_btn.icon().isNull()
        dialog.close()

    def test_detail_dialog_buttons_show_their_text(self, app):
        from ui.detail_dialog import EntryDetailDialog
        dialog = self._show(app, EntryDetailDialog(dict(PASSWORDS[0])))
        self._assert_button_text_fits(dialog)
        toggle = next(b for b in dialog.findChildren(QtWidgets.QPushButton)
                      if b.text() == '显示')
        toggle.click()
        assert toggle.text() == '隐藏'
        assert any(text == PASSWORDS[0]['password'] for text in labels(dialog)), '显示后没有露出密码'
        toggle.click()
        assert toggle.text() == '显示'
        assert not any(text == PASSWORDS[0]['password'] for text in labels(dialog))
        dialog.close()

    def test_detail_dialog_shows_a_short_entry_without_scrolling(self, app):
        """验证码一行曾被挤到滚动区外——条目不长时不该需要滚动"""
        from ui.detail_dialog import EntryDetailDialog
        entry = dict(PASSWORDS[0], totp_secret=TOTP_SECRET)
        dialog = self._show(app, EntryDetailDialog(entry))
        assert dialog._scroll.verticalScrollBar().maximum() == 0
        self._assert_inside(dialog, [dialog._totp_value,
                                     *dialog.findChildren(QtWidgets.QPushButton)])
        dialog.close()

    def test_detail_dialog_never_outgrows_the_screen(self, app):
        from ui.detail_dialog import EntryDetailDialog
        entry = dict(PASSWORDS[0], notes='很长的备注。' * 300, totp_secret=TOTP_SECRET)
        dialog = self._show(app, EntryDetailDialog(entry))
        assert dialog.height() <= dialog.screen().availableGeometry().height() - 80
        assert dialog._scroll.verticalScrollBar().maximum() > 0   # 放不下的交给滚动区
        dialog.close()

    def test_quick_search_rows_are_tall_enough(self, app):
        """列表项不设尺寸提示时按一行文字的高度排，两行的结果被裁掉上半截"""
        from ui.components.quick_search import QuickSearchDialog
        dialog = QuickSearchDialog()
        dialog.open_with(PASSWORDS)
        settle(app)
        assert dialog.results.count() == len(PASSWORDS)
        for i in range(dialog.results.count()):
            item = dialog.results.item(i)
            row = dialog.results.itemWidget(item)
            assert item.sizeHint().height() >= row.sizeHint().height()
        dialog.close()

    def test_dashboard_cards_do_not_frame_their_labels(self, app):
        """卡片样式表不带选择器时，背景 / 描边 / 圆角会级联到卡内每个标签"""
        from ui.components.health_dashboard import HealthDashboardWidget
        from utils import design_tokens
        from utils.styles import ThemeManager
        surface = design_tokens.tokens(ThemeManager.current())['bg.surface']
        captions = ('弱密码', '超龄（>90 天）', '已启用 2FA')
        dashboard = HealthDashboardWidget()
        dashboard.rebuild(PASSWORDS)
        dashboard.resize(900, 600)
        self._show(app, dashboard)

        cards = [label.parentWidget() for label in dashboard.findChildren(QtWidgets.QLabel)
                 if label.text() in captions]
        assert len(cards) == 3
        framed = []
        for card in cards:
            image = card.grab().toImage()
            ratio = image.devicePixelRatio()
            for label in card.findChildren(QtWidgets.QLabel):
                top = label.mapTo(card, QtCore.QPoint(label.width() // 2, 0))
                painted = image.pixelColor(round(top.x() * ratio),
                                           round(top.y() * ratio)).name()
                if painted != surface:
                    framed.append((label.text(), painted))
        assert not framed, f'卡片里的标签被套上了边框: {framed}'
        dashboard.close()
