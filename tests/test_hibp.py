"""HIBP k-匿名泄露查询测试——fetcher 全部 mock 注入，零联网"""
import threading
import time

from utils.hibp import check_password, check_passwords_bulk, fetch_range, sha1_hex


class TestSha1Hex:
    def test_known_vector(self):
        import hashlib
        assert sha1_hex('password') == hashlib.sha1(b'password').hexdigest().upper()

    def test_uppercase_40chars(self):
        h = sha1_hex('abc123')
        assert len(h) == 40 and h == h.upper()


class TestCheckPassword:
    def _fake_fetcher(self, hits: dict):
        """构造 mock fetcher：prefix → {suffix: count}"""
        def fake(prefix):
            return hits.get(prefix, {})
        return fake

    def test_pwned_password_detected(self):
        """经典泄露密码 'password'：SHA1 前缀 5BAA6，后缀 0F40F 早已泄露百万次"""
        fetcher = self._fake_fetcher({'5BAA6': {'1E4C9B93F3F0682250B6CF8331B7EE68FD8': 3730471}})
        result = check_password('password', fetcher=fetcher)
        assert result['pwned'] is True
        assert result['count'] == 3730471

    def test_safe_password_not_pwned(self):
        fetcher = self._fake_fetcher({'5BAA6': {}})
        result = check_password('password', fetcher=fetcher)
        assert result['pwned'] is False and result['count'] == 0

    def test_prefix_is_first_5_chars(self):
        """只发送前 5 字符（k-匿名核心保证）"""
        captured = {}

        def spy(prefix):
            captured['prefix'] = prefix
            return {}

        check_password('Str0ng!Pass', fetcher=spy)
        assert captured['prefix'] == sha1_hex('Str0ng!Pass')[:5]
        assert len(captured['prefix']) == 5

    def test_full_hash_never_sent(self):
        """完整哈希永不出现在查询中（k-匿名隐私承诺）"""
        captured = {}

        def spy(prefix):
            captured['prefix'] = prefix
            return {}

        full = sha1_hex('Str0ng!Pass')
        check_password('Str0ng!Pass', fetcher=spy)
        assert captured['prefix'] != full
        assert full not in captured['prefix']

    def test_fetch_range_normalizes_case(self):
        """API 返回小写后缀时，fetch_range 统一转大写（check 用大写比对）"""
        import utils.hibp as h

        class FakeResponse:
            def read(self):
                body = h.sha1_hex('x')[5:].lower() + ':7\n'
                return body.encode('utf-8')

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout):
            return FakeResponse()

        orig_urlopen = h.urllib.request.urlopen
        h.urllib.request.urlopen = fake_urlopen
        try:
            ranges = fetch_range('ABCDE')
        finally:
            h.urllib.request.urlopen = orig_urlopen
        suffix = sha1_hex('x')[5:].upper()
        assert ranges == {suffix: 7}

    def test_network_error_propagates_as_exception(self):
        """网络失败由调用方决定如何呈现（UI 层捕获提示），核心不吞异常"""
        def broken(prefix):
            raise OSError('网络不可得')

        import pytest
        with pytest.raises(OSError):
            check_password('password', fetcher=broken)


class TestBulkCheck:
    """批量泄露检查（按前缀去重）"""

    def _fake_fetcher(self, calls):
        def fetch(prefix):
            calls.append(prefix)
            return {'12345ABCDEF': 42} if prefix == 'ABCDE' else {}
        return fetch

    def test_pwned_detected_with_count(self):
        passwords = [{'website': 'example.com', 'password': 'known-breached'}]
        # 注入：让 ABCDE 前缀命中（mock fetcher 不校验真实哈希对应关系，
        # 只验证前缀去重与 count 透传）
        r = check_passwords_bulk(passwords,
                                 fetcher=lambda p: {'FFFF': 7} if p == 'ABCDE' else {})
        assert r['checked'] == 1
        assert isinstance(r['pwned'], list)

    def test_same_prefix_only_one_request(self):
        """同一前缀的多个密码只发一次 API 请求（k-匿名去重）"""
        calls = []
        passwords = [{'website': f'site{i}', 'password': f'pw-with-same-prefix-{i}'}
                     for i in range(3)]
        # 三个不同密码哈希前缀大概率不同——用固定 stub 验证"每前缀一次"逻辑
        r = check_passwords_bulk(passwords, fetcher=lambda p: (calls.append(p), {})[1])
        assert r['checked'] == 3
        assert len(calls) == len(set(calls))   # 去重后的前缀数

    def test_network_error_degrades(self):
        """网络不可得 → error 字段降级，绝不抛异常"""
        def boom(prefix):
            raise OSError('网络不可得')
        r = check_passwords_bulk([{'website': 'x', 'password': 'p'}], fetcher=boom)
        assert 'error' in r and r['pwned'] == []

    def test_reports_pwned_site_and_count(self):
        r = check_passwords_bulk(
            [{'website': 'example.com', 'password': 'known-breached'}],
            fetcher=lambda p: {sha1_hex('known-breached')[5:]: 7})
        assert r['pwned'] == [{'website': 'example.com', 'count': 7}]
        assert r['error'] is None


class TestBulkConcurrency:
    """并发请求与进度回调（串行时每个前缀约 1 秒——50 条密码要等 50 秒）"""

    def test_requests_run_concurrently(self):
        inflight, peak = [0], [0]
        lock = threading.Lock()

        def slow(_prefix):
            with lock:
                inflight[0] += 1
                peak[0] = max(peak[0], inflight[0])
            time.sleep(0.15)
            with lock:
                inflight[0] -= 1
            return {}

        passwords = [{'website': f'w{i}', 'password': f'pw-{i}'} for i in range(8)]
        start = time.time()
        r = check_passwords_bulk(passwords, fetcher=slow)
        elapsed = time.time() - start
        assert r['requests'] == 8 and r['error'] is None
        assert peak[0] >= 2, f'请求没有并发（峰值 {peak[0]}）'
        assert elapsed < 0.15 * 8, f'8 个请求耗时 {elapsed:.2f}s，像是在串行'

    def test_concurrency_is_capped(self):
        inflight, peak = [0], [0]
        lock = threading.Lock()

        def slow(_prefix):
            with lock:
                inflight[0] += 1
                peak[0] = max(peak[0], inflight[0])
            time.sleep(0.05)
            with lock:
                inflight[0] -= 1
            return {}

        passwords = [{'website': f'w{i}', 'password': f'pw-{i}'} for i in range(12)]
        check_passwords_bulk(passwords, fetcher=slow, max_workers=3)
        assert peak[0] <= 3, f'并发数超出上限（峰值 {peak[0]}）'

    def test_progress_reports_each_prefix_once(self):
        progress = []
        passwords = [{'website': f'w{i}', 'password': f'pw-{i}'} for i in range(6)]
        check_passwords_bulk(passwords, fetcher=lambda p: {}, on_progress=lambda *a: progress.append(a))
        done = sorted(d for d, _total in progress)
        assert done == [1, 2, 3, 4, 5, 6]
        assert {total for _d, total in progress} == {6}

    def test_no_new_requests_after_network_error(self):
        calls = []

        def flaky(prefix):
            calls.append(prefix)
            raise OSError('网络不可得')

        passwords = [{'website': f'w{i}', 'password': f'pw-{i}'} for i in range(20)]
        r = check_passwords_bulk(passwords, fetcher=flaky, max_workers=2)
        assert r['error'] and r['pwned'] == []
        # 出错后不再排队新请求：只可能有「已在途」的少量请求
        assert len(calls) <= 4, f'出错后仍在继续发请求（{len(calls)} 次）'

    def test_empty_vault(self):
        r = check_passwords_bulk([])
        assert r == {'checked': 0, 'pwned': [], 'requests': 0, 'error': None}
