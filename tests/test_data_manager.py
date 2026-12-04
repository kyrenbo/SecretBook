"""DataManager 单元测试（含 v1.0 → v1.1 数据迁移回归测试）"""
import base64
import hashlib
import json
from pathlib import Path

import pytest

from utils.crypto import CryptoManager
from utils.data_manager import DataManager


@pytest.fixture()
def dm(tmp_path):
    """使用临时目录的 DataManager，不碰用户真实数据"""
    return DataManager(data_dir=str(tmp_path / '.secretbook'))


def _make_v1_user(users: dict, username: str, password: str, passwords: list):
    """按 v1.0 原始算法构造旧格式用户记录（用于迁移测试）"""
    legacy_key = CryptoManager.generate_legacy_key(username)
    encrypted_items = []
    for i, pwd in enumerate(passwords, start=1):
        plain = json.dumps(pwd, ensure_ascii=False)
        encrypted_items.append({
            'id': i,
            'data': CryptoManager.encrypt_data(plain, legacy_key),
            'created_at': '2025-07-29T10:00:00',
        })
    users[username] = {
        'password_hash': hashlib.sha256(password.encode()).hexdigest(),
        'created_at': '2025-07-29T10:00:00',
        'passwords': encrypted_items,
    }


class TestRegisterLogin:
    def test_register_and_login(self, dm):
        assert dm.register_user('alice', 'pass123')
        assert dm.login_user('alice', 'pass123')
        assert dm.current_user == 'alice'
        assert dm.encryption_key is not None

    def test_duplicate_register_rejected(self, dm):
        dm.register_user('alice', 'pass123')
        assert not dm.register_user('alice', 'other')

    def test_wrong_password_rejected(self, dm):
        dm.register_user('alice', 'pass123')
        assert not dm.login_user('alice', 'wrong!')

    def test_unknown_user_rejected(self, dm):
        assert not dm.login_user('ghost', 'whatever')

    def test_v2_record_format(self, dm):
        """新记录必须带 version 2 与独立盐"""
        dm.register_user('alice', 'pass123')
        user = dm.load_users()['alice']
        assert user['version'] == 2
        assert user['iterations'] == CryptoManager.ITERATIONS
        assert len(base64.b64decode(user['login_salt'])) == CryptoManager.SALT_SIZE
        assert len(base64.b64decode(user['kdf_salt'])) == CryptoManager.SALT_SIZE
        assert user['login_salt'] != user['kdf_salt']

    def test_no_bare_sha256_hash(self, dm):
        """不再存储裸 SHA256 口令哈希（v1.0 漏洞回归测试）"""
        dm.register_user('alice', 'pass123')
        user = dm.load_users()['alice']
        assert user['password_hash'] != hashlib.sha256(b'pass123').hexdigest()

    def test_password_does_not_unlock_when_username_known(self, dm):
        """仅凭用户名无法解密（v1.0 核心漏洞回归测试）"""
        dm.register_user('alice', 'correct-pass')
        dm.login_user('alice', 'correct-pass')
        dm.save_password({'website': 'github.com', 'username': 'a', 'password': 's3cret'},
                         force_save=True)

        # 攻击者知道用户名，尝试用 v1.0 方式（用户名派生密钥）解密
        users = dm.load_users()
        legacy_key = CryptoManager.generate_legacy_key('alice')
        item = users['alice']['passwords'][0]
        with pytest.raises(ValueError):
            CryptoManager.decrypt_data(item['data'], legacy_key)


class TestPasswordCRUD:
    def test_save_and_get(self, dm):
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'github.com', 'username': 'a', 'password': 'x'}, force_save=True)
        rows = dm.get_user_passwords()
        assert len(rows) == 1
        assert rows[0]['website'] == 'github.com'

    def test_data_encrypted_at_rest(self, dm):
        """落盘的记录必须是密文"""
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'github.com', 'username': 'a', 'password': 'topsecret'},
                         force_save=True)
        raw = json.dumps(dm.load_users())
        assert 'topsecret' not in raw
        assert 'github.com' not in raw

    def test_duplicate_check(self, dm):
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'github.com', 'username': 'a', 'password': 'x'})
        ok, _msg, dup = dm.save_password({'website': 'GitHub.com', 'username': 'A', 'password': 'y'})
        assert not ok and dup is not None  # 大小写不敏感去重

    def test_update_password(self, dm):
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'site', 'username': 'a', 'password': 'old'}, force_save=True)
        ok, _, _ = dm.update_password(1, {'website': 'site', 'username': 'a', 'password': 'new'})
        assert ok
        assert dm.get_user_passwords()[0]['password'] == 'new'

    def test_id_not_reused_after_delete(self, dm):
        """删除后新增不复用旧 ID（v1.0 缺陷回归测试，计数器单调递增）"""
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        for i in range(3):
            dm.save_password({'website': f's{i}', 'username': 'a', 'password': 'x'}, force_save=True)
        dm.delete_password(3)
        dm.save_password({'website': 'new', 'username': 'a', 'password': 'x'}, force_save=True)
        dm.save_password({'website': 'new2', 'username': 'a', 'password': 'x'}, force_save=True)
        ids = [r['id'] for r in dm.get_user_passwords()]
        assert ids == [1, 2, 4, 5]  # 已分配的 id=3 永不复用，4/5 均为新 ID

    def test_corrupted_item_skipped(self, dm):
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'good', 'username': 'a', 'password': 'x'}, force_save=True)
        users = dm.load_users()
        users['alice']['passwords'].append({'id': 99, 'data': 'garbage', 'created_at': 'x'})
        dm.save_users(users)
        rows = dm.get_user_passwords()
        assert len(rows) == 1 and rows[0]['website'] == 'good'


class TestV1Migration:
    def test_migration_preserves_passwords(self, tmp_path):
        """v1.0 用户首次登录自动迁移，密码完整保留"""
        users_file = tmp_path / '.secretbook' / 'users.json'
        users_file.parent.mkdir()
        old = {}
        _make_v1_user(old, 'alice', 'old-pass', [
            {'website': 'github.com', 'username': 'a', 'password': 'p1'},
            {'website': 'gitlab.com', 'username': 'b', 'password': 'p2'},
        ])
        users_file.write_text(json.dumps(old, ensure_ascii=False), encoding='utf-8')

        dm = DataManager(data_dir=str(users_file.parent))
        assert dm.login_user('alice', 'old-pass')  # 旧口令直接可用
        rows = dm.get_user_passwords()
        assert {(r['website'], r['password']) for r in rows} == \
            {('github.com', 'p1'), ('gitlab.com', 'p2')}

        # 落盘格式已升级
        user = dm.load_users()['alice']
        assert user['version'] == 2
        assert 'login_salt' in user and 'kdf_salt' in user

    def test_migration_wrong_password_rejected(self, tmp_path):
        users_file = tmp_path / '.secretbook' / 'users.json'
        users_file.parent.mkdir()
        old = {}
        _make_v1_user(old, 'alice', 'old-pass', [])
        users_file.write_text(json.dumps(old), encoding='utf-8')

        dm = DataManager(data_dir=str(users_file.parent))
        assert not dm.login_user('alice', 'wrong')
        assert dm.load_users()['alice'].get('version', 1) == 1  # 未迁移

    def test_migration_single_corrupted_item(self, tmp_path):
        """个别损坏记录不阻塞整体迁移"""
        users_file = tmp_path / '.secretbook' / 'users.json'
        users_file.parent.mkdir()
        old = {}
        _make_v1_user(old, 'alice', 'p', [
            {'website': 'good.com', 'username': 'a', 'password': 'x'},
        ])
        old['alice']['passwords'].append({'id': 2, 'data': 'corrupted!', 'created_at': 'x'})
        users_file.write_text(json.dumps(old, ensure_ascii=False), encoding='utf-8')

        dm = DataManager(data_dir=str(users_file.parent))
        assert dm.login_user('alice', 'p')
        assert len(dm.get_user_passwords()) == 1


class TestExportImport:
    EXPORT_PWD = 'export-secret'

    def test_export_import_roundtrip(self, tmp_path):
        export_file = str(tmp_path / 'backup.sbk')

        dm1 = DataManager(data_dir=str(tmp_path / 'd1'))
        dm1.register_user('alice', 'pass123')
        dm1.login_user('alice', 'pass123')
        for i in range(3):
            dm1.save_password({'website': f's{i}', 'username': 'u', 'password': f'p{i}'},
                              force_save=True)
        assert dm1.export_passwords(export_file, self.EXPORT_PWD)

        # 新设备、不同账号，凭导出口令恢复（替换模式）
        dm2 = DataManager(data_dir=str(tmp_path / 'd2'))
        dm2.register_user('bob', 'pass456')
        dm2.login_user('bob', 'pass456')
        ok, _msg, _dups = dm2.import_passwords(
            export_file, self.EXPORT_PWD, merge_mode=False)
        assert ok
        assert len(dm2.get_user_passwords()) == 3

    def test_wrong_export_password_fails(self, tmp_path):
        export_file = str(tmp_path / 'backup.sbk')
        dm1 = DataManager(data_dir=str(tmp_path / 'd1'))
        dm1.register_user('a', 'pass123')
        dm1.login_user('a', 'pass123')
        dm1.save_password({'website': 's', 'username': 'u', 'password': 'p'}, force_save=True)
        dm1.export_passwords(export_file, self.EXPORT_PWD)

        dm2 = DataManager(data_dir=str(tmp_path / 'd2'))
        dm2.register_user('b', 'pass456')
        dm2.login_user('b', 'pass456')
        ok, msg, _ = dm2.import_passwords(export_file, 'wrong-password')
        assert not ok and '口令' in msg

    def test_export_not_encrypted_with_login_key(self, tmp_path):
        """导出文件与登录密钥无关（跨设备恢复的关键）"""
        export_file = str(tmp_path / 'backup.sbk')
        dm1 = DataManager(data_dir=str(tmp_path / 'd1'))
        dm1.register_user('a', 'pass123')
        dm1.login_user('a', 'pass123')
        dm1.save_password({'website': 's', 'username': 'u', 'password': 'p'}, force_save=True)
        assert dm1.export_passwords(export_file, self.EXPORT_PWD)

        raw = json.loads(Path(export_file).read_text(encoding='utf-8'))
        assert raw['format'] == 'SecretBook_Export_v2.0'
        assert 'kdf_salt' in raw and raw['iterations'] == CryptoManager.ITERATIONS
        with pytest.raises(ValueError):
            CryptoManager.decrypt_data(raw['data'], dm1.encryption_key)

    def test_import_legacy_v1_export(self, tmp_path):
        """v1.0 旧格式备份无需口令即可导入（历史兼容）"""
        export_file = tmp_path / 'old.sbk'
        legacy_key = CryptoManager.generate_legacy_key('alice')
        payload = {'passwords': [{'website': 'old-site', 'username': 'u', 'password': 'p'}]}
        encrypted = CryptoManager.encrypt_data(json.dumps(payload, ensure_ascii=False), legacy_key)
        export_file.write_text(
            json.dumps({'format': 'SecretBook_Export_v1.0', 'data': encrypted}, ensure_ascii=False),
            encoding='utf-8')

        dm = DataManager(data_dir=str(tmp_path / 'd'))
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        ok, _msg, _dups = dm.import_passwords(str(export_file), '')
        assert ok and len(dm.get_user_passwords()) == 1

    def test_import_detects_duplicates(self, tmp_path):
        export_file = str(tmp_path / 'backup.sbk')
        dm1 = DataManager(data_dir=str(tmp_path / 'd1'))
        dm1.register_user('a', 'pass123')
        dm1.login_user('a', 'pass123')
        dm1.save_password({'website': 'site', 'username': 'u', 'password': 'p'}, force_save=True)
        dm1.export_passwords(export_file, self.EXPORT_PWD)

        dm2 = DataManager(data_dir=str(tmp_path / 'd2'))
        dm2.register_user('b', 'pass456')
        dm2.login_user('b', 'pass456')
        dm2.save_password({'website': 'site', 'username': 'u', 'password': 'local'}, force_save=True)
        ok, _msg, dups = dm2.import_passwords(export_file, self.EXPORT_PWD)
        assert ok and len(dups) == 1

    def test_import_rejects_invalid_file(self, tmp_path):
        bad = tmp_path / 'bad.json'
        bad.write_text('{"hello": "world"}', encoding='utf-8')
        dm = DataManager(data_dir=str(tmp_path / 'd'))
        dm.register_user('a', 'pass123')
        dm.login_user('a', 'pass123')
        ok, _msg, _ = dm.import_passwords(str(bad), 'any')
        assert not ok

    def test_export_requires_password(self, tmp_path):
        dm = DataManager(data_dir=str(tmp_path / 'd1'))
        dm.register_user('a', 'pass123')
        dm.login_user('a', 'pass123')
        assert not dm.export_passwords(str(tmp_path / 'x.sbk'), '')


class TestAtomicWrite:
    def test_no_tmp_file_left_behind(self, dm):
        dm.register_user('alice', 'pass123')
        assert not list(dm.data_dir.glob('*.tmp'))

    def test_corrupted_file_raises_clear_error(self, tmp_path):
        data_dir = tmp_path / '.secretbook'
        data_dir.mkdir()
        (data_dir / 'users.json').write_text('{broken json', encoding='utf-8')
        dm = DataManager(data_dir=str(data_dir))
        with pytest.raises(ValueError, match='损坏'):
            dm.login_user('alice', 'x')


class TestPasswordHistory:
    """密码历史版本：更新留旧（上限3版）+ 回滚"""

    def _setup_with_one(self, dm):
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'site', 'username': 'u', 'password': 'v1-old-sentinel-value-with-length',
                          'notes': ''}, force_save=True)

    def test_update_keeps_old_version(self, dm):
        self._setup_with_one(dm)
        dm.update_password(1, {'website': 'site', 'username': 'u',
                               'password': 'v2', 'notes': ''}, force_update=True)
        history = dm.get_password_history(1)
        assert len(history) == 1
        assert history[0]['password'] == 'v1-old-sentinel-value-with-length'

    def test_revert_restores_previous(self, dm):
        self._setup_with_one(dm)
        dm.update_password(1, {'website': 'site', 'username': 'u',
                               'password': 'v2', 'notes': ''}, force_update=True)
        ok, _msg, data = dm.revert_password(1)
        assert ok and data['password'] == 'v1-old-sentinel-value-with-length'
        current = dm.get_user_passwords()[0]
        assert current['password'] == 'v1-old-sentinel-value-with-length'

    def test_history_capped_at_limit(self, dm):
        self._setup_with_one(dm)
        for i in range(2, 8):
            dm.update_password(1, {'website': 'site', 'username': 'u',
                                   'password': f'v{i}', 'notes': ''}, force_update=True)
        assert len(dm.get_password_history(1)) == 3  # 上限 3

    def test_revert_without_history_fails(self, dm):
        self._setup_with_one(dm)
        ok, msg, _ = dm.revert_password(1)
        assert not ok and '没有' in msg

    def test_history_encrypted_at_rest(self, dm):
        self._setup_with_one(dm)
        dm.update_password(1, {'website': 'site', 'username': 'u',
                               'password': 'v2-new-sentinel-value-also-long', 'notes': ''}, force_update=True)
        raw = json.dumps(dm.load_users())
        assert 'v1-old-sentinel-value-with-length' not in raw
        assert 'v2-new-sentinel-value-also-long' not in raw

    def test_history_survives_migration(self, tmp_path):
        """v1.0 迁移后 update 依然能建历史（老记录无 history 键）"""
        users_file = tmp_path / '.secretbook' / 'users.json'
        users_file.parent.mkdir()
        old = {}
        _make_v1_user(old, 'alice', 'p', [
            {'website': 'site', 'username': 'u', 'password': 'old-v1'}])
        users_file.write_text(json.dumps(old, ensure_ascii=False), encoding='utf-8')

        dm = DataManager(data_dir=str(users_file.parent))
        assert dm.login_user('alice', 'p')
        dm.update_password(1, {'website': 'site', 'username': 'u',
                               'password': 'new-v2', 'notes': ''}, force_update=True)
        history = dm.get_password_history(1)
        assert len(history) == 1 and history[0]['password'] == 'old-v1'


class TestTrayPolicy:
    """托盘最小化判定（纯逻辑，无 Qt 依赖）"""

    def test_disabled_setting_means_real_close(self):
        from utils.tray_policy import should_minimize_to_tray
        assert should_minimize_to_tray(True, False) is False

    def test_enabled_setting_means_minimize(self):
        from utils.tray_policy import should_minimize_to_tray
        assert should_minimize_to_tray(True, True) is True

    def test_not_close_requested_never_minimizes(self):
        """非关闭请求（如程序性隐藏）不触发最小化分支"""
        from utils.tray_policy import should_minimize_to_tray
        assert should_minimize_to_tray(False, True) is False

    def test_read_setting_variants(self):
        from utils.tray_policy import read_minimize_setting

        class FakeSettings:
            def __init__(self, stored):
                self._stored = stored

            def value(self, key, default):
                return self._stored

        assert read_minimize_setting(FakeSettings(True)) is True
        assert read_minimize_setting(FakeSettings('true')) is True
        assert read_minimize_setting(FakeSettings(1)) is True
        assert read_minimize_setting(FakeSettings('false')) is False
        assert read_minimize_setting(FakeSettings(False)) is False


class TestTotpFieldStorage:
    """TOTP 密钥字段的加密存储与迁移兼容"""

    def test_totp_secret_encrypted_at_rest(self, dm):
        """totp_secret 与密码一样必须密文落盘"""
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'site', 'username': 'u',
                          'password': 'x', 'totp_secret': 'JBSWY3DPEHPK3PXP'},
                         force_save=True)
        raw = json.dumps(dm.load_users())
        assert 'JBSWY3DPEHPK3PXP' not in raw

    def test_totp_secret_roundtrip(self, dm):
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'site', 'username': 'u',
                          'password': 'x', 'totp_secret': 'JBSWY3DPEHPK3PXP'},
                         force_save=True)
        row = dm.get_user_passwords()[0]
        assert row['totp_secret'] == 'JBSWY3DPEHPK3PXP'

    def test_entries_without_totp_field(self, dm):
        """旧条目无 totp_secret 字段——get 返回后 .get 缺省为空不炸"""
        dm.register_user('alice', 'pass123')
        dm.login_user('alice', 'pass123')
        dm.save_password({'website': 'old', 'username': 'u',
                          'password': 'x'}, force_save=True)
        row = dm.get_user_passwords()[0]
        assert row.get('totp_secret', '') == ''
