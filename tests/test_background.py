"""后台任务执行器（纯逻辑，零 Qt）——结果 / 异常 / 进度回调的契约。"""
import threading
import time

import pytest

from utils.background import BackgroundRunner


@pytest.fixture
def results():
    return []


def _wait(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class TestSubmit:
    def test_result_delivered_with_task_id(self, results):
        runner = BackgroundRunner(lambda tid, res: results.append((tid, res)))
        task_id = runner.submit(lambda a, b: a + b, 2, b=3)
        assert _wait(lambda: results)
        assert results[0] == (task_id, 5)

    def test_returns_immediately_without_blocking_caller(self):
        release = threading.Event()

        def slow():
            release.wait(5)
            return 'done'

        runner = BackgroundRunner(lambda *_: None)
        start = time.time()
        runner.submit(slow)
        assert time.time() - start < 0.5, 'submit 必须立即返回，不能等任务跑完'
        release.set()

    def test_task_ids_are_unique(self, results):
        runner = BackgroundRunner(lambda tid, res: results.append((tid, res)))
        ids = {runner.submit(lambda: None) for _ in range(20)}
        assert len(ids) == 20

    def test_callback_runs_on_worker_thread(self, results):
        threads = []
        runner = BackgroundRunner(lambda _tid, _res: threads.append(threading.current_thread()))
        runner.submit(lambda: None)
        assert _wait(lambda: threads)
        # 回调在工作线程——GUI 层必须自己转回主线程（ui/background.py 负责这件事）
        assert threads[0] is not threading.main_thread()
        assert threads[0].name.startswith('background-')

    def test_worker_thread_is_daemon(self):
        """守护线程：进程退出不需要等它——否则关应用时会被一个挂起的网络请求拖住"""
        seen = []
        runner = BackgroundRunner(lambda *_: None)
        runner.submit(lambda: seen.append(threading.current_thread()))
        assert _wait(lambda: seen)
        assert seen[0].daemon is True


class TestExceptions:
    def test_exception_becomes_result(self, results):
        """后台线程里未捕获的异常只会静默丢失——必须转交给调用方"""
        runner = BackgroundRunner(lambda tid, res: results.append((tid, res)))
        runner.submit(lambda: 1 / 0)
        assert _wait(lambda: results)
        _task_id, payload = results[0]
        assert isinstance(payload, ZeroDivisionError)

    def test_callback_still_runs_after_failure(self, results):
        runner = BackgroundRunner(lambda tid, res: results.append((tid, res)))
        runner.submit(lambda: (_ for _ in ()).throw(RuntimeError('x')))
        runner.submit(lambda: 'ok')
        assert _wait(lambda: len(results) == 2)
        assert {type(r[1]).__name__ for r in results} == {'RuntimeError', 'str'}


class TestProgress:
    def test_progress_forwarded_with_same_task_id(self, results):
        progress = []
        runner = BackgroundRunner(lambda tid, res: results.append((tid, res)),
                                  on_progress=lambda tid, p: progress.append((tid, p)))

        def work(on_progress=None):
            for i in range(3):
                on_progress(i + 1, 3)
            return 'done'

        task_id = runner.submit(work, progress_kwarg='on_progress')
        assert _wait(lambda: results)
        assert progress == [(task_id, (1, 3)), (task_id, (2, 3)), (task_id, (3, 3))]

    def test_progress_not_injected_without_kwarg_name(self, results):
        """不指定 progress_kwarg 就不注入——免得撞上函数自己的参数名"""
        seen = {}
        runner = BackgroundRunner(lambda tid, res: results.append((tid, res)),
                                  on_progress=lambda *_: None)
        runner.submit(lambda **kw: seen.update(kw) or 'ok')
        assert _wait(lambda: results)
        assert seen == {}

    def test_progress_not_injected_without_handler(self):
        seen, done = {}, []
        runner = BackgroundRunner(lambda *_: done.append(1))   # 没有 on_progress
        runner.submit(lambda **kw: seen.update(kw) or 'ok', progress_kwarg='on_progress')
        assert _wait(lambda: done)
        assert seen == {}
