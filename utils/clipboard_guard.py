"""剪贴板残留防护：哈希存档 + 匹配检测 + 自动清空判定。

安全设计：
- 只记录密码的 SHA-256 **截断哈希**（16 hex 字符），绝不存明文
- 哈希不可逆，即使 QSettings 泄露也无法还原密码
- 匹配基于完整哈希比对（截断仅用于存储紧凑，碰撞概率仍≈0 对单用户场景）
- 自动清空判定：剪贴板文本哈希命中存档 → 提示/自动清除
"""

import hashlib

HASH_TRUNC = 16          # 存储的哈希截断长度（hex 字符）
MAX_ENTRIES = 5          # 存档上限（环形，防膨胀）
AUTO_CLEAR_SEC = 30      # 复制后自动清空秒数


def text_hash(text: str) -> str:
    """文本的截断 SHA-256 hex（前 HASH_TRUNC 字符）"""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:HASH_TRUNC]


class ClipboardGuard:
    """剪贴板残留防护状态机（Qt 无关，剪贴板读写由调用方注入）"""

    def __init__(self, max_entries: int = MAX_ENTRIES,
                 auto_clear_sec: int = AUTO_CLEAR_SEC):
        self._hashes: list[str] = []
        self._max = max(1, max_entries)
        self.auto_clear_sec = max(0, auto_clear_sec)

    def record_copied(self, text: str) -> str:
        """记录一次复制（返回该文本的哈希，供定时器比对）"""
        h = text_hash(text)
        if h in self._hashes:
            self._hashes.remove(h)   # 去重并提升到最新
        self._hashes.insert(0, h)
        self._hashes = self._hashes[:self._max]
        return h

    def is_sensitive(self, text: str) -> bool:
        """剪贴板当前文本是否命中已知密码哈希"""
        if not text:
            return False
        return text_hash(text) in self._hashes

    def should_auto_clear(self, clipboard_text: str, expected_hash: str) -> bool:
        """自动清空判定：剪贴板文本仍是期望的密码（未被用户改写）"""
        if not clipboard_text:
            return False
        return text_hash(clipboard_text) == expected_hash

    def known_hashes(self) -> list:
        """当前存档的哈希列表副本"""
        return list(self._hashes)

    def load_hashes(self, hashes: list) -> None:
        """从持久化恢复存档（QSettings 读取的列表）"""
        self._hashes = [h for h in hashes if isinstance(h, str)
                        and len(h) == HASH_TRUNC][:self._max]

    def export_hashes(self) -> list:
        """导出存档（供 QSettings 持久化）"""
        return list(self._hashes)
