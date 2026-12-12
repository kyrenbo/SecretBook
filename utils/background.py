"""后台任务执行器——耗时工作放守护线程，结果回调（纯标准库，零 Qt 依赖）。

为什么不用 QThread：
- 发起任务的对象（如健康报告对话框）可能在任务完成前就被关掉。QThread 随父对象一起
  销毁时若还在跑，Qt 报「Destroyed while thread is still running」并崩溃；为了不崩而
  等它跑完，关窗又会卡住（单个网络请求的超时长达 10 秒）
- 守护线程没有这两个问题：进程退出即结束；迟到的结果由调用方按任务号丢弃

回调在**工作线程**里调用——GUI 层必须转回主线程（见 ui/background.py）。
"""
from __future__ import annotations

import itertools
import threading
from typing import Callable


class BackgroundRunner:
    """提交任务 → 守护线程执行 → ``on_result(task_id, result)``。

    ``fn`` 抛出的异常不外泄，而是作为 result 交给 ``on_result``——后台线程里未捕获的
    异常只会静默丢失，调用方必须能知道任务失败了。
    """

    def __init__(self, on_result: Callable[[int, object], None],
                 on_progress: Callable[[int, tuple], None] | None = None):
        self._on_result = on_result
        self._on_progress = on_progress
        self._ids = itertools.count(1)

    def submit(self, fn: Callable, /, *args, progress_kwarg: str | None = None,
               **kwargs) -> int:
        """后台执行 ``fn(*args, **kwargs)``，立即返回任务号。

        progress_kwarg: ``fn`` 的哪个关键字参数接收进度回调 ``fn(已完成, 总数)``；
        只有构造时给了 on_progress 才会注入。
        """
        task_id = next(self._ids)
        if progress_kwarg is not None and self._on_progress is not None:
            kwargs[progress_kwarg] = lambda *progress: self._on_progress(task_id, progress)

        def _target():
            try:
                result = fn(*args, **kwargs)
            except Exception as e:   # 后台任务的一切异常都转交给调用方
                result = e
            self._on_result(task_id, result)

        threading.Thread(target=_target, daemon=True, name=f'background-{task_id}').start()
        return task_id
