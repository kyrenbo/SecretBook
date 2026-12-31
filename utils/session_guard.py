"""会话空闲自动锁定守卫。

使用方式（主窗口）：
    guard = SessionGuard(timeout_minutes=10)
    guard.lock_required.connect(main_window.force_lock)
    # 在 QApplication 事件过滤器中把用户活动喂给 guard.note_activity()
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal


class SessionGuard(QObject):
    """空闲超时后发出 lock_required 信号。

    - timeout_minutes: 空闲阈值（分钟）；None 或 <=0 表示禁用
    - note_activity(): 任何用户交互（鼠标/键盘/窗口激活）都应调用，
      重置空闲计时
    """

    lock_required = Signal()

    def __init__(self, timeout_minutes: int | None = 10, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.lock_required.emit)
        self.set_timeout(timeout_minutes)

    def set_timeout(self, minutes: int | None):
        """设置空闲阈值（分钟）；None/0/负数 = 禁用"""
        if not minutes or minutes <= 0:
            self._timer.stop()
            self._timeout_ms = 0
        else:
            self._timeout_ms = int(minutes * 60 * 1000)
            if self._timer.isActive():
                # 热更新阈值：以剩余逻辑重新计时
                self._timer.start(self._timeout_ms)
            else:
                self._timer.start(self._timeout_ms)

    def is_enabled(self) -> bool:
        return self._timeout_ms > 0

    def timeout_minutes(self) -> int | None:
        return self._timeout_ms // 60000 if self._timeout_ms else None

    def note_activity(self):
        """记录一次用户活动，重置空闲计时（禁用状态下空操作）"""
        if self._timeout_ms > 0:
            self._timer.start(self._timeout_ms)

    def stop(self):
        """停止守卫（窗口关闭/注销时调用）"""
        self._timer.stop()
