"""安全日志时间线：敏感操作事件记录。

设计：
- **仅内存、不落盘**——日志本身不成为新的敏感数据泄露面；
  进程退出即消失，重启清零
- 环形上限（默认 200 条），防长期驻留内存膨胀
- 线程安全（UI 与后台操作都会记录）
"""

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

MAX_ENTRIES = 200

# 事件类型白名单（保持语义清晰，避免自由文本类型污染统计）
EVENT_LOGIN_SUCCESS = 'login_success'
EVENT_LOGIN_FAILURE = 'login_failure'
EVENT_LOGOUT = 'logout'
EVENT_EXPORT = 'export'
EVENT_IMPORT = 'import'
EVENT_CSV_PLAINTEXT = 'csv_plaintext_export'
EVENT_REVERT = 'revert'
EVENT_LOCK = 'auto_lock'


@dataclass
class LogEntry:
    """单条安全日志"""

    ts: datetime
    event: str
    detail: str = ''
    extra: dict = field(default_factory=dict)


class SecurityLog:
    """线程安全的内存安全日志（环形上限）"""

    def __init__(self, max_entries: int = MAX_ENTRIES):
        self._lock = threading.Lock()
        self._entries: list[LogEntry] = []
        self._max = max(10, max_entries)

    def record(self, event: str, detail: str = '', **extra) -> None:
        """记录一条事件（extra 可携带结构化上下文，如条目数/文件名）"""
        entry = LogEntry(
            ts=datetime.now(), event=event, detail=detail, extra=dict(extra))
        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self._max:
                self._entries = self._entries[-self._max:]

    def entries(self, event: Optional[str] = None) -> list:
        """返回日志副本（新→旧排序）；event 可过滤类型"""
        with self._lock:
            items = list(self._entries)
        if event:
            items = [e for e in items if e.event == event]
        items.reverse()
        return items

    def count(self, event: Optional[str] = None) -> int:
        with self._lock:
            if event:
                return sum(1 for e in self._entries if e.event == event)
            return len(self._entries)

    def clear(self):
        with self._lock:
            self._entries.clear()
