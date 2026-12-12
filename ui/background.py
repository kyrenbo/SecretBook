"""后台任务的结果 / 进度转回 GUI 线程。

utils.background.BackgroundRunner 在工作线程里回调；这里用一个**应用级长驻**的信号载体
把结果排到接收方所在线程（Qt 跨线程信号 = 排队连接，线程安全）。

连接的是接收方的**方法**：接收方（对话框）销毁时 Qt 自动断开——迟到的结果不会调到
已删除的对象上。载体自身长驻，所以从工作线程 emit 永远安全。
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Signal

from utils.background import BackgroundRunner


class _ResultCarrier(QObject):
    result_ready = Signal(int, object)     # (task_id, 结果或 Exception)
    progress_ready = Signal(int, object)   # (task_id, 进度参数元组)


_CARRIER = _ResultCarrier()
_RUNNER: BackgroundRunner | None = None


def run_in_background(fn: Callable, /, *args, on_done: Callable, on_progress: Callable | None = None,
                      progress_kwarg: str | None = None, **kwargs) -> int:
    """后台执行 ``fn``；完成后在**接收方所在线程**调用 ``on_done(task_id, result)``。

    on_done / on_progress 必须是某个 QObject 的方法（如 ``self._on_done``），这样接收方
    销毁时连接自动断开。槽收到的是载体上全部任务的结果，需按 task_id 过滤。
    """
    global _RUNNER
    if _RUNNER is None:
        _RUNNER = BackgroundRunner(
            on_result=lambda task_id, payload: _CARRIER.result_ready.emit(task_id, payload),
            on_progress=lambda task_id, progress: _CARRIER.progress_ready.emit(task_id, progress))
    _CARRIER.result_ready.connect(on_done)
    if on_progress is not None:
        _CARRIER.progress_ready.connect(on_progress)
    return _RUNNER.submit(fn, *args, progress_kwarg=progress_kwarg, **kwargs)
