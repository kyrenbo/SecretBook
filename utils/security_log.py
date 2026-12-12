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
EVENT_MANUAL_LOCK = 'lock_overlay'      # 手动锁屏 / 遮罩解锁 / 解锁失败（同一事件，detail 区分）
EVENT_EXPORT_DENIED = 'export_denied'  # 明文导出确认词错误
EVENT_STATS_VIEWED = 'stats_viewed'
EVENT_DELETE_ENTRY = 'delete_entry'

# 事件 → 中文标签。桌面安全日志对话框与 Web 日志页共用同一词表——
# 新增事件必须在此登记，否则界面回落显示原始英文事件名
EVENT_LABELS = {
    EVENT_LOGIN_SUCCESS: '登录成功',
    EVENT_LOGIN_FAILURE: '登录失败',
    EVENT_LOGOUT: '注销',
    EVENT_LOCK: '自动锁定',
    EVENT_MANUAL_LOCK: '锁屏',
    EVENT_EXPORT: '导出加密备份',
    EVENT_IMPORT: '导入',
    EVENT_CSV_PLAINTEXT: '明文 CSV 导出',
    EVENT_EXPORT_DENIED: '导出被拒绝',
    EVENT_REVERT: '版本回滚',
    EVENT_STATS_VIEWED: '查看统计',
    EVENT_DELETE_ENTRY: '删除条目',
}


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

    def entries_for(self, user: str) -> list:
        """某账户的事件（新→旧）。

        record(user=…) 打的账户标。Web 版同一进程里可以换账户登录——时间线按账户隔离，
        后登录的人看不到前一个账户的操作记录。
        """
        return [e for e in self.entries() if e.extra.get('user') == user]

    def count(self, event: Optional[str] = None) -> int:
        with self._lock:
            if event:
                return sum(1 for e in self._entries if e.event == event)
            return len(self._entries)

    def clear(self):
        with self._lock:
            self._entries.clear()
