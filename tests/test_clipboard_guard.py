"""剪贴板残留防护测试：哈希存档/匹配/自动清空判定/持久化回环"""
from utils.clipboard_guard import ClipboardGuard, text_hash


class TestTextHash:
    def test_deterministic(self):
        assert text_hash('abc') == text_hash('abc')

    def test_truncated(self):
        assert len(text_hash('abc')) == 16

    def test_different_text_different_hash(self):
        assert text_hash('a') != text_hash('b')


class TestClipboardGuard:
    def test_record_and_match(self):
        guard = ClipboardGuard()
        guard.record_copied('Str0ng!Pass')
        assert guard.is_sensitive('Str0ng!Pass') is True

    def test_non_sensitive(self):
        guard = ClipboardGuard()
        guard.record_copied('Str0ng!Pass')
        assert guard.is_sensitive('hello world') is False

    def test_empty_text_not_sensitive(self):
        guard = ClipboardGuard()
        guard.record_copied('Str0ng!Pass')
        assert guard.is_sensitive('') is False

    def test_ring_cap(self):
        guard = ClipboardGuard(max_entries=3)
        for pwd in ('pw1', 'pw2', 'pw3', 'pw4'):
            guard.record_copied(pwd)
        hashes = guard.known_hashes()
        assert len(hashes) == 3
        # pw1（最旧）被挤出
        assert text_hash('pw1') not in hashes

    def test_dedup_promotes_to_newest(self):
        guard = ClipboardGuard(max_entries=3)
        guard.record_copied('pw1')
        guard.record_copied('pw2')
        guard.record_copied('pw1')   # 重复复制 → 提升到最新
        assert text_hash('pw1') == guard.known_hashes()[0]

    def test_load_export_roundtrip(self):
        guard1 = ClipboardGuard()
        guard1.record_copied('Str0ng!Pass')
        exported = guard1.export_hashes()

        guard2 = ClipboardGuard()
        guard2.load_hashes(exported)
        assert guard2.is_sensitive('Str0ng!Pass') is True

    def test_load_rejects_bad_length(self):
        guard = ClipboardGuard()
        guard.load_hashes(['short', 'x' * 16, 123])
        assert len(guard.known_hashes()) == 1   # 只有合法长度的保留


class TestAutoClear:
    def test_should_clear_when_unchanged(self):
        guard = ClipboardGuard()
        h = guard.record_copied('Str0ng!Pass')
        assert guard.should_auto_clear('Str0ng!Pass', h) is True

    def test_no_clear_when_user_changed_clipboard(self):
        """用户复制了别的内容 → 不自动清除（不误清用户数据）"""
        guard = ClipboardGuard()
        h = guard.record_copied('Str0ng!Pass')
        assert guard.should_auto_clear('user copied other text', h) is False

    def test_no_clear_on_empty(self):
        guard = ClipboardGuard()
        h = guard.record_copied('Str0ng!Pass')
        assert guard.should_auto_clear('', h) is False
