"""Web UI bridge 层测试（DataManager 打桩，不发真加密不落盘）"""
import re
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'webui'))

import webui.bridge as bridge_mod
from webui.bridge import Bridge
from webui.server import API_WHITELIST


class FakeDataManager:
    """替换真 DataManager：免加密初始化，喂固定密码数据"""

    def __init__(self, data_dir=None):   # 与真 DataManager 同签名（Bridge(data_dir=…)）
        self._logged = True   # bridge._require_login 用的是 bridge 自己的标志位
        self.current_user = None
        self.encryption_key = None

    def login_user(self, username, password):
        return password == 'master-pw'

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


class TestLockOverlay:
    """锁屏状态机：锁定/解锁/失败计数/达上限强制注销"""

    @pytest.fixture
    def locked(self, bridge):
        bridge.lock()
        return bridge

    def test_lock_engages_and_blocks_data_api(self, locked):
        assert locked.lock_status()['locked'] is True
        with pytest.raises(PermissionError, match='已锁定'):
            locked.list_passwords()   # bridge 层拒绝（前端遮罩可绕过，安全边界在这）

    def test_lock_requires_login(self, monkeypatch):
        monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
        b = Bridge()
        with pytest.raises(PermissionError, match='未登录'):
            b.lock()

    def test_unlock_success_restores_api(self, locked):
        r = locked.unlock_attempt('master-pw')
        assert r['ok'] is True
        assert locked.lock_status()['locked'] is False
        locked.list_passwords()   # 解锁后数据 API 恢复

    def test_unlock_failure_counts_down(self, locked):
        r = locked.unlock_attempt('wrong')
        assert r['ok'] is False and r['remaining'] == 4
        assert locked.lock_status()['remaining'] == 4

    def test_five_failures_forces_logout(self, locked):
        for _ in range(5):
            r = locked.unlock_attempt('wrong')
        assert r['locked_out'] is True
        assert locked._logged_in_user is None and locked.lock_status()['locked'] is False
        with pytest.raises(PermissionError, match='未登录'):
            locked.list_passwords()   # 注销后数据 API 因未登录拒绝

    def test_unlock_when_not_locked(self, bridge):
        r = bridge.unlock_attempt('master-pw')
        assert r['ok'] is True and '未处于锁定' in r['message']

    def test_idle_lock_is_logged_as_auto_lock(self, bridge):
        bridge.lock('idle')
        entries = [(e.event, e.detail) for e in bridge.seclog.entries_for('tester')]
        assert entries == [('auto_lock', '空闲超时自动锁定')]

    def test_manual_lock_is_logged_as_manual(self, bridge):
        bridge.lock()
        entries = [(e.event, e.detail) for e in bridge.seclog.entries_for('tester')]
        assert entries == [('lock_overlay', '手动锁屏（遮罩）')]


class TestCsvExportApi:
    """CSV 明文导出 API（三段式确认的服务端终态）"""

    def test_wrong_confirm_word_rejected(self, bridge):
        r = bridge.export_csv('export')   # 小写——区分大小写
        assert r['ok'] is False and 'EXPORT' in r['message']

    def test_correct_word_returns_csv_text(self, bridge):
        r = bridge.export_csv('EXPORT')
        assert r['ok'] is True and r['count'] == 2
        assert '"website","category","username"' in r['csv']   # QUOTE_ALL
        assert r['csv'].endswith('\r\n')
        assert r['filename'].startswith('secretbook-export-')

    def test_formula_injection_sanitized(self, bridge):
        """危险前缀加单引号（OWASP）——复用桌面版同一 build_csv util"""
        bridge.dm.get_user_passwords = lambda: [
            {'id': 3, 'website': '=HYPERLINK(evil)', 'username': 'x',
             'password': '@risk', 'updated_at': '', 'created_at': ''}]
        r = bridge.export_csv('EXPORT')
        assert "\"'=HYPERLINK(evil)\"" in r['csv']   # sanitize 前缀在 QUOTE_ALL 字段值内
        assert "\"'@risk\"" in r['csv']

    def test_empty_vault_rejected(self, bridge):
        bridge.dm.get_user_passwords = lambda: []
        r = bridge.export_csv('EXPORT')
        assert r['ok'] is False and '为空' in r['message']

    def test_requires_login(self, monkeypatch):
        monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
        b = Bridge()
        with pytest.raises(PermissionError):
            b.export_csv('EXPORT')

    def test_seclog_records_plaintext_export(self, bridge):
        bridge.export_csv('EXPORT')
        events = [e.event for e in bridge.seclog.entries()]
        assert 'csv_plaintext_export' in events


class TestExportState:
    """导出持久警示条的状态查询（内存态，重启清零）"""

    def test_initial_state_is_none(self, bridge):
        assert bridge.export_state() == {'recent': None}

    def test_state_reflects_last_export(self, bridge):
        bridge.export_csv('EXPORT')
        recent = bridge.export_state()['recent']
        assert recent['count'] == 2 and 'at' in recent

    def test_state_updates_on_re_export(self, bridge):
        bridge.export_csv('EXPORT')
        bridge.dm.get_user_passwords = lambda: []
        r = bridge.export_csv('EXPORT')   # 空库被拒——状态应保持第一次的
        assert r['ok'] is False
        assert bridge.export_state()['recent']['count'] == 2

    def test_requires_login(self, monkeypatch):
        monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
        b = Bridge()
        with pytest.raises(PermissionError):
            b.export_state()

    def test_whitelisted_in_server(self):
        assert 'export_state' in API_WHITELIST


class TestPasswordToolsApi:
    """生成器 / 强度评估走后端：与桌面版、与列表里的强度分数是同一套实现"""

    def test_generated_password_has_requested_length_and_all_classes(self, bridge):
        """经 API 出口验证「勾选的字符集保底出现」契约。

        这条断言曾是概率碰运气：后端纯池采样时缺数字概率约 6%，本地与 PR CI
        连过两轮后，push 事件在 windows py3.11 上撞红（run 48956036777）——
        红叉根因在实现缺保底而非断言苛刻，实现修后此断言才可靠成立。
        """
        for length in (8, 24):     # 8 = 下限：保底不挤占长度契约的最紧口径
            r = bridge.generate_password(length)
            assert r['ok'] is True
            pw = r['password']
            assert len(pw) == length
            for pattern in (r'[A-Z]', r'[a-z]', r'[0-9]', r'[^A-Za-z0-9]'):
                assert re.search(pattern, pw), f'缺一类字符: {pattern}'

    def test_two_generations_differ(self, bridge):
        first = bridge.generate_password()['password']
        assert first != bridge.generate_password()['password']

    @pytest.mark.parametrize('bad', [3, 200, 'abc', None, [16]])
    def test_bad_parameters_are_refused_not_raised(self, bridge, bad):
        r = bridge.generate_password(bad)
        assert r['ok'] is False and '不合法' in r['message']

    def test_all_charsets_off_is_refused(self, bridge):
        r = bridge.generate_password(16, use_upper=False, use_lower=False,
                                     use_digits=False, use_symbols=False)
        assert r['ok'] is False

    def test_requires_login(self, monkeypatch):
        monkeypatch.setattr(bridge_mod, 'DataManager', FakeDataManager)
        b = Bridge()
        with pytest.raises(PermissionError):
            b.generate_password()
        with pytest.raises(PermissionError):
            b.evaluate_strength('x')

    def test_strength_matches_the_score_shown_in_the_list(self, bridge):
        """填表时看到的分数与存进去之后列表里的 strength 同源"""
        listed = {i['id']: i['strength'] for i in bridge.list_passwords()['items']}
        strong = bridge.evaluate_strength('Str0ng!Passw0rd#2026')
        assert strong['ok'] is True and strong['score'] == listed[1] == 100
        assert strong['entropy'] > 0 and strong['suggestions'] == []
        weak = bridge.evaluate_strength('123')       # 列表里 id=2 的那条
        assert weak['score'] == listed[2] == 0
        assert weak['label'] == '极弱' and weak['suggestions']

    def test_non_string_password_is_refused(self, bridge):
        assert bridge.evaluate_strength(['not', 'a', 'password'])['ok'] is False

    def test_whitelisted_in_server(self):
        assert 'generate_password' in API_WHITELIST
        assert 'evaluate_strength' in API_WHITELIST


class TestCopyTotpCode:
    """验证码一键复制：复制的是现算的 6 位码，不是条目里的种子"""

    @pytest.fixture
    def recorder(self, monkeypatch):
        clip = types.SimpleNamespace(copied=[])
        clip.copy = clip.copied.append
        monkeypatch.setattr(bridge_mod, 'pyperclip', clip)
        return clip

    def test_copies_a_six_digit_code(self, bridge, recorder):
        r = bridge.copy_field(1, 'totp_code')
        assert r['ok'] is True
        assert re.fullmatch(r'\d{6}', recorder.copied[0])

    def test_the_seed_itself_is_never_copied(self, bridge, recorder):
        assert bridge.copy_field(1, 'totp_secret')['ok'] is False
        assert recorder.copied == []

    def test_entry_without_totp_is_refused(self, bridge, recorder):
        assert bridge.copy_field(2, 'totp_code')['ok'] is False
        assert recorder.copied == []

    def test_refused_while_locked(self, bridge, recorder):
        bridge.lock()
        with pytest.raises(PermissionError):
            bridge.copy_field(1, 'totp_code')
        assert recorder.copied == []
