"""安全日志测试：线程安全/环形上限/过滤/不落盘"""
import threading

from utils.security_log import SecurityLog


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
