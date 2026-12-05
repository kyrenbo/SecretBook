"""health_report 密码库健康扫描测试"""
from utils.health_report import scan_password_health


def _entry(website, username, password):
    return {'website': website, 'username': username, 'password': password,
            'category': '', 'notes': '', 'url': '', 'id': 1}


class TestScanHealth:
    def test_empty_vault(self):
        r = scan_password_health([])
        assert r['total'] == 0 and r['health_score'] == 100
        assert r['weak'] == [] and r['reused'] == []

    def test_healthy_vault_full_score(self):
        pwds = [_entry('a.com', 'u1', 'Xk9$mP2vLq8#nR4t'),
                _entry('b.com', 'u2', 'T6!wqZ@pLm9#vRx2&Kd5$Ns8%Jg3*Ue7')]
        r = scan_password_health(pwds)
        assert r['health_score'] == 100 and r['issues_count'] == 0

    def test_weak_passwords_detected_sorted(self):
        pwds = [_entry('a.com', 'u', 'Xk9$mP2vLq8#nR4t'),
                _entry('b.com', 'u', '123456'),
                _entry('c.com', 'u', 'qwerty12')]
        r = scan_password_health(pwds)
        assert len(r['weak']) == 2
        # 极弱(123456, score 0)排在弱(qwerty12)前面
        assert r['weak'][0][0]['password'] == '123456'

    def test_reuse_same_site_grouped(self):
        pwds = [_entry('a.com', 'u1', 'samePwd!23x'),
                _entry('a.com', 'u2', 'samePwd!23x')]
        r = scan_password_health(pwds)
        assert len(r['reused']) == 1
        assert r['reused'][0]['cross_site'] is False

    def test_cross_site_reuse_flagged_and_first(self):
        pwds = [_entry('a.com', 'u1', 'samePwd!23x'),
                _entry('b.com', 'u2', 'samePwd!23x'),
                _entry('c.com', 'u3', 'samePwd!23x'),
                _entry('x.com', 'u4', 'anotherPwd!9z'),
                _entry('y.com', 'u5', 'anotherPwd!9z')]
        r = scan_password_health(pwds)
        assert len(r['reused']) == 2
        # 跨站组排第一
        assert r['reused'][0]['cross_site'] is True
        assert len(r['reused'][0]['entries']) == 3

    def test_score_deduction_weights(self):
        base = [_entry('ok.com', 'u', 'Xk9$mP2vLq8#nR4t')]
        one_weak = scan_password_health([*base, _entry('w.com', 'u', '123456')])
        assert one_weak['health_score'] == 85  # 100 - 15
        one_reused = scan_password_health([*base[:1],
            _entry('r1.com', 'u', 'ReusedPwd!7k'),
            _entry('r2.com', 'u', 'ReusedPwd!7k')])
        assert one_reused['health_score'] == 90  # 100 - 10

    def test_score_clamped_at_zero(self):
        pwds = [_entry(f'{i}.com', 'u', '123456') for i in range(10)]
        r = scan_password_health(pwds)
        assert r['health_score'] == 0  # 10 弱密码 -150 → clamp

    def test_readonly(self):
        """扫描绝不修改输入条目"""
        pwds = [_entry('a.com', 'u', '123456')]
        import copy
        snapshot = copy.deepcopy(pwds)
        scan_password_health(pwds)
        assert pwds == snapshot


class TestPasswordAge:
    """密码年龄分析（超 90 天建议更换）"""

    def _entry_with_age(self, days: int, website='old.com') -> dict:
        from datetime import datetime, timedelta
        stamp = (datetime.now() - timedelta(days=days)).isoformat()
        return {'website': website, 'username': 'u', 'password': 'St Ron9$Gp3',
                'updated_at': stamp}

    def test_stale_detected_and_sorted(self):
        from datetime import datetime, timedelta
        pwds = [self._entry_with_age(400, 'a.com'),
                self._entry_with_age(200, 'b.com'),
                self._entry_with_age(10, 'fresh.com')]
        result = scan_password_health(pwds)
        assert len(result['stale']) == 2
        assert result['stale'][0][0]['website'] == 'a.com'   # 400 天排前
        assert result['stale'][0][1] == 400

    def test_fresh_not_flagged(self):
        from datetime import datetime, timedelta
        stamp = (datetime.now() - timedelta(days=30)).isoformat()
        result = scan_password_health([{'website': 'x', 'username': 'u',
                                        'password': 'Str0ng!Pass', 'updated_at': stamp}])
        assert result['stale'] == []

    def test_stale_penalizes_score(self):
        from datetime import datetime, timedelta
        strong = {'website': 'ok.com', 'username': 'u', 'password': 'Str0ng!Pass',
                  'updated_at': datetime.now().isoformat()}
        stale = {'website': 'old.com', 'username': 'u', 'password': 'O1d!Secret#V9',
                 'updated_at': (datetime.now() - timedelta(days=365)).isoformat()}
        base = scan_password_health([strong])
        with_stale = scan_password_health([strong, stale])
        assert with_stale['health_score'] == base['health_score'] - 5

    def test_no_timestamp_not_flagged(self):
        result = scan_password_health([{'website': 'x', 'username': 'u',
                                        'password': 'whatever!'}])
        assert result['stale'] == []
        # 无时间戳不扣分（无法判断年龄不冤枉）

    def test_score_clamp_with_stale(self):
        pwds = [self._entry_with_age(400, f's{i}.com') for i in range(30)]
        assert scan_password_health(pwds)['health_score'] == 0
