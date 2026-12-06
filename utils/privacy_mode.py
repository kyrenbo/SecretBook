"""防肩窥模式（Privacy Mode）状态机。

设计：
- 快捷键一键触发，敏感内容模糊/隐藏 N 秒后自动恢复
- 状态机纯逻辑（无 Qt 依赖），UI 层订阅状态变化做视觉呈现
- 手动恢复提前结束（不等计时器走完）
"""

import time
from typing import Optional

DEFAULT_DURATION_SEC = 3.0


class PrivacyModeState:
    """防肩窥状态机（时间戳驱动，便于测试注入时钟）"""

    def __init__(self, duration_sec: float = DEFAULT_DURATION_SEC):
        self.duration = max(0.5, duration_sec)
        self._until: Optional[float] = None

    def activate(self, now: Optional[float] = None) -> float:
        """激活防肩窥，返回恢复时刻的时间戳"""
        now = time.time() if now is None else now
        self._until = now + self.duration
        return self._until

    def deactivate(self) -> None:
        """手动提前恢复（不等计时器）"""
        self._until = None

    def is_active(self, now: Optional[float] = None) -> bool:
        """当前是否处于防肩窥状态"""
        if self._until is None:
            return False
        now = time.time() if now is None else now
        if now >= self._until:
            self._until = None   # 到期自动复位
            return False
        return True

    def remaining_sec(self, now: Optional[float] = None) -> float:
        """剩余秒数（未激活返回 0）"""
        if not self.is_active(now):
            return 0.0
        now = time.time() if now is None else now
        return max(0.0, self._until - now)
