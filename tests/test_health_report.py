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
        one_weak = scan_password_health(base + [_entry('w.com', 'u', '123456')])
        assert one_weak['health_score'] == 85  # 100 - 15
        one_reused = scan_password_health(base[:1] + [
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
