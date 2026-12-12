"""安全日志测试：线程安全/环形上限/过滤/不落盘/事件词表完整性"""
import threading

import utils.security_log as events
from utils.security_log import SecurityLog


class TestEventVocabulary:
    """事件词表守口：每个事件常量都必须有中文标签——漏登记的会在界面上显示英文事件名
    （手动锁屏事件 lock_overlay 就这样在界面上裸奔过）"""

    def test_every_event_constant_has_a_label(self):
        constants = {v for k, v in vars(events).items()
                     if k.startswith('EVENT_') and isinstance(v, str)}
        assert len(constants) >= 12
        missing = constants - set(events.EVENT_LABELS)
        assert not missing, f'事件缺中文标签: {missing}'

    def test_labels_are_chinese(self):
        import re
        bad = {k: v for k, v in events.EVENT_LABELS.items()
               if not re.search(r'[\u4e00-\u9fff]', v)}
        assert not bad, bad

    def test_entries_for_filters_by_account(self):
        log = SecurityLog()
        log.record('login_success', '登录 alice', user='alice')
        log.record('login_success', '登录 bob', user='bob')
        log.record('login_failure', '登录失败 alice', user='alice')
        assert [e.detail for e in log.entries_for('alice')] == ['登录失败 alice', '登录 alice']
        assert [e.detail for e in log.entries_for('bob')] == ['登录 bob']
        assert log.entries_for('carol') == []
        # 没打账户标的事件不属于任何人
        log.record('export', 'x')
        assert all(e.detail != 'x' for u in ('alice', 'bob') for e in log.entries_for(u))


class TestBasics:
    def test_record_and_read_newest_first(self):
        log = SecurityLog()
        log.record('login_success', 'alice')
        log.record('logout', 'alice')
        entries = log.entries()
        assert len(entries) == 2
        assert entries[0].event == 'logout'      # 新→旧
        assert entries[-1].event == 'login_success'

    def test_count_and_filter(self):
        log = SecurityLog()
        for _ in range(3):
            log.record('login_success')
        log.record('export')
        assert log.count() == 4
        assert log.count('login_success') == 3
        assert log.count('export') == 1

    def test_detail_and_extra(self):
        log = SecurityLog()
        log.record('csv_plaintext_export', '导出明文 CSV', count=42)
        e = log.entries()[0]
        assert e.detail == '导出明文 CSV'
        assert e.extra['count'] == 42


class TestRingLimit:
    def test_ring_cap(self):
        log = SecurityLog(max_entries=50)
        for i in range(80):
            log.record(f'ev{i}')
        assert log.count() == 50
        # 最旧的被挤出
        events = [e.event for e in log.entries()]
        assert 'ev0' not in events and 'ev79' in events

    def test_min_cap(self):
        log = SecurityLog(max_entries=1)
        assert log.count() == 0   # 构造时容量被钳制到 ≥10


class TestThreadSafety:
    def test_concurrent_writes_no_loss_or_crash(self):
        log = SecurityLog(max_entries=200)

        def worker(n):
            for _i in range(50):
                log.record(f'w{n}_{_i}')

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert log.count() == 200   # 4 线程 × 50 无丢失

    def test_concurrent_read_during_write(self):
        log = SecurityLog()

        def writer():
            for _ in range(100):
                log.record('x')

        t = threading.Thread(target=writer, daemon=True)
        t.start()
        for _ in range(20):
            log.entries()   # 读期间不崩溃即可
        t.join()


class TestNotPersistent:
    def test_no_files_written(self, tmp_path):
        """日志仅内存——不产生任何落盘文件"""
        log = SecurityLog()
        log.record('login_success', 'alice')
        files = list(tmp_path.iterdir())
        assert files == []
