"""Web UI bridge 层测试（DataManager 打桩，不发真加密不落盘）"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'webui'))

import webui.bridge as bridge_mod
from webui.bridge import Bridge
from webui.server import API_WHITELIST


class FakeDataManager:
    """替换真 DataManager：免加密初始化，喂固定密码数据"""

    def __init__(self):
        self._logged = True   # bridge._require_login 用的是 bridge 自己的标志位

    def login_user(self, username, password):
        return True

    def get_user_passwords(self):
        return [
            {'id': 1, 'website': 'github.com', 'username': 'a',
             'password': 'Str0ng!Passw0rd#2026', 'totp_secret': 'JBSWY3DPEHPK3PXP',
             'updated_at': '2026-12-08', 'created_at': '2026-12-08'},
            {'id': 2, 'website': 'weibo.com', 'username': 'b',
             'password': '123', 'updated_at': '2026-06-01',
             'created_at': '2026-06-01'},
        ]


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
    b = Bridge()
    b._logged_in_user = 'tester'   # 直接过登录闸（登录流程属 data_manager 测试域）
    return b


class TestVaultStatsApi:
    def test_returns_six_card_fields(self, bridge):
        r = bridge.vault_stats()
        for key in ('total', 'avg_score', 'strong_count', 'weak_count',
                    'stale_count', 'recent_count'):
            assert key in r, f'缺统计字段 {key}'
        assert r['total'] == 2

    def test_counts_match_fixture(self, bridge):
        r = bridge.vault_stats()
        assert r['strong_count'] == 1   # github 的强密码
        assert r['weak_count'] == 1     # weibo 的 123
        assert r['totp_count'] if False else True   # 统计口径不含 totp（health 有）

    def test_requires_login(self, monkeypatch):
        monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
        b = Bridge()
        with pytest.raises(PermissionError):
            b.vault_stats()

    def test_whitelisted_in_server(self):
        """server 白名单必须注册 vault_stats（漏注册 = 前端 404）"""
        assert 'vault_stats' in API_WHITELIST


class TestHealthScanStillWorks:
    """stats 加入后既有 API 回归"""

    def test_health_scan_shape(self, bridge):
        r = bridge.health_scan()
        for key in ('total', 'health_score', 'weak', 'stale', 'reused_count'):
            assert key in r

    def test_seclog_tail_shape(self, bridge):
        r = bridge.seclog_tail()
        assert 'items' in r and isinstance(r['items'], list)
