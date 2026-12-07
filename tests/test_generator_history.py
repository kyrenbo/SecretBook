"""生成器历史回选测试：环形/去重提升/掩码/清空——纯逻辑，不碰 Qt"""
from utils.password_tools import GeneratorHistory


class TestAdd:
    def test_add_new(self):
        h = GeneratorHistory()
        assert h.add('Abc123!@') is True
        assert h.items() == ['Abc123!@']

    def test_empty_ignored(self):
        h = GeneratorHistory()
        assert h.add('') is False
        assert len(h) == 0

    def test_dedup_promotes(self):
        h = GeneratorHistory()
        h.add('A1')
        h.add('B2')
        h.add('A1')
        assert h.items() == ['A1', 'B2']

    def test_ring_cap(self):
        h = GeneratorHistory(max_entries=3)
        for pw in ('p1', 'p2', 'p3', 'p4'):
            h.add(pw)
        assert h.items() == ['p4', 'p3', 'p2']   # 最旧 p1 被挤出

    def test_dedup_does_not_evict(self):
        """去重提升不应挤出任何条目"""
        h = GeneratorHistory(max_entries=3)
        for pw in ('p1', 'p2', 'p3'):
            h.add(pw)
        h.add('p1')
        assert len(h) == 3


class TestMask:
    def test_mask_middle(self):
        assert GeneratorHistory.mask('Abc123!@') == 'A******@'   # 8 字符 → 6 星

    def test_mask_short_all_stars(self):
        assert GeneratorHistory.mask('a1') == '**'
        assert GeneratorHistory.mask('a') == '*'

    def test_mask_empty(self):
        assert GeneratorHistory.mask('') == ''


class TestClear:
    def test_clear(self):
        h = GeneratorHistory()
        h.add('p1')
        h.add('p2')
        h.clear()
        assert h.items() == []
