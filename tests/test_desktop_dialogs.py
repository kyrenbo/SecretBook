"""桌面对话框的 Qt 级测试（离屏渲染）。

CI 不装 PySide6——整套 skip；本地真验证。覆盖的都是桌面版复盘时实测确认的问题：
- 健康报告的泄露检查同步跑在 GUI 线程（每个前缀约 1 秒，50 条密码 = 50 秒未响应）
- 安全日志对话框的「清空日志」重跑 setup_ui()：对话框已有布局，Qt 拒绝再挂一个，
  内存清了界面不刷
- 手动锁屏事件在日志里显示英文原名 lock_overlay
"""
import gc
import os
import threading
import time

import pytest

# 必须在导入 Qt 之前设置
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

QtWidgets = pytest.importorskip('PySide6.QtWidgets', reason='桌面 UI 测试需要 PySide6')

PASSWORDS = [
    {'id': 1, 'website': 'GitHub', 'username': 'a', 'password': 'Str0ng!Passw0rd#2026',
     'totp_secret': '', 'notes': '', 'updated_at': '2026-12-01', 'created_at': '2026-12-01'},
    {'id': 2, 'website': '微博', 'username': 'b', 'password': '123',
     'totp_secret': '', 'notes': '', 'updated_at': '2026-12-01', 'created_at': '2026-12-01'},
]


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
