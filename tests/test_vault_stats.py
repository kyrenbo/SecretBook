"""vault_stats 密码库统计测试"""
from datetime import datetime, timedelta

from utils.vault_stats import get_vault_stats


def _entry(website='x.com', password='Str0ng!Pass', updated_days_ago=None):
    e = {'website': website, 'username': 'u', 'password': password,
         'category': '', 'url': '', 'totp_secret': '', 'notes': ''}
    if updated_days_ago is not None:
        stamp = (datetime.now() - timedelta(days=updated_days_ago)).isoformat()
        e['created_at'] = stamp
        e['updated_at'] = stamp
    return e


class TestVaultStats:
    def test_empty_vault(self):
        r = get_vault_stats([])
        assert r['total'] == 0 and r['avg_score'] is None
        assert r['strong_count'] == 0 and r['weak_count'] == 0

    def test_basic_counts(self):
        pwds = [_entry('a.com', 'Str0ng!Pass'),
                _entry('b.com', 'An0ther!Str0ng'),
                _entry('c.com', 'weak12')]
        r = get_vault_stats(pwds)
        assert r['total'] == 3
        assert r['strong_count'] == 2
        assert r['weak_count'] == 1
        assert 0 <= r['avg_score'] <= 4

    def test_stale_count_uses_90day_limit(self):
        pwds = [_entry('old.com', 'Str0ng!Pass', updated_days_ago=400),
                _entry('new.com', 'Str0ng!Pass', updated_days_ago=5)]
        r = get_vault_stats(pwds)
        assert r['stale_count'] == 1

    def test_recent_counts_last_7days(self):
        pwds = [_entry('a.com', 'Str0ng!Pass', updated_days_ago=2),
                _entry('b.com', 'An0ther!Str0ng', updated_days_ago=10),
                _entry('c.com', 'Third!Str0ng4')]   # 无时间戳不计
        r = get_vault_stats(pwds)
        assert r['recent_count'] == 1

    def test_avg_score_rounded(self):
        pwds = [_entry('a.com', 'weak12'),
                _entry('b.com', 'weak12')]
        r = get_vault_stats(pwds)
        assert isinstance(r['avg_score'], float)

    def test_readonly(self):
        import copy
        pwds = [_entry('a.com', 'Str0ng!Pass', updated_days_ago=1)]
        snap = copy.deepcopy(pwds)
        get_vault_stats(pwds)
        assert pwds == snap
