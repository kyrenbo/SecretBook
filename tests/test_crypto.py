"""CryptoManager 单元测试"""
import base64

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from utils.crypto import CryptoManager


class TestSalt:
    def test_generate_salt_random(self):
        """每次生成的盐都不相同且长度正确"""
        salts = {CryptoManager.generate_salt() for _ in range(20)}
        assert len(salts) == 20
        assert all(len(s) == CryptoManager.SALT_SIZE for s in salts)


class TestDeriveKey:
    def test_deterministic_with_same_salt(self):
        """同密码同盐派生结果一致"""
        salt = CryptoManager.generate_salt()
        k1 = CryptoManager.derive_key('pass123', salt)
        k2 = CryptoManager.derive_key('pass123', salt)
        assert k1 == k2

    def test_different_salt_different_key(self):
        """不同盐派生不同密钥（修复 v1.0 固定盐问题）"""
        k1 = CryptoManager.derive_key('pass123', CryptoManager.generate_salt())
        k2 = CryptoManager.derive_key('pass123', CryptoManager.generate_salt())
        assert k1 != k2

    def test_different_password_different_key(self):
        salt = CryptoManager.generate_salt()
        assert CryptoManager.derive_key('a', salt) != CryptoManager.derive_key('b', salt)

    def test_key_is_valid_fernet_key(self):
        key = CryptoManager.derive_key('pass', CryptoManager.generate_salt())
        Fernet(key)  # 能构造 Fernet 即为合法密钥

    def test_not_hardcoded_for_username(self):
        """同一用户名不再产生相同密钥（v1.0 核心漏洞回归测试）"""
        salt = CryptoManager.generate_salt()
        assert CryptoManager.derive_key('alice', salt) != CryptoManager.generate_legacy_key('alice')


class TestPasswordHashing:
    def test_hash_matches_verify(self):
        salt = CryptoManager.generate_salt()
        h = CryptoManager.hash_password('secret', salt)
        assert CryptoManager.verify_password('secret', salt, h)
        assert not CryptoManager.verify_password('wrong', salt, h)

    def test_hash_and_key_use_different_salts_in_record(self, tmp_path):
        """用户记录中口令哈希盐与加密密钥盐分离（用途域分离）。

        注意：不能用同一盐比较 hash_password 与 derive_key 的编码字符串——
        两者是同一原始字节的 base64 与 urlsafe-base64 编码，当原始字节
        恰好不含 +、/ 字符时两种编码字符串相同，会以 ~20% 概率随机失败。
        真正的安全性质是"记录中两个盐互不相同"，而非编码字符串不同。
        """
        from utils.data_manager import DataManager

        dm = DataManager(data_dir=str(tmp_path / '.sb'))
        dm.register_user('a', 'p')
        user = dm.load_users()['a']
        assert user['login_salt'] != user['kdf_salt']

    def test_b64_format(self):
        salt = CryptoManager.generate_salt()
        h = CryptoManager.hash_password('p', salt)
        base64.b64decode(h)  # 可解码
        assert len(base64.b64decode(h)) == 32


class TestLegacy:
    def test_legacy_key_matches_v1_scheme(self):
        """旧版派生算法与 v1.0 代码逐位一致（硬编码校验向量，防止迁移回归）"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b'secretbook_salt_2024',
            iterations=100_000,
        )
        expected = base64.urlsafe_b64encode(kdf.derive(b'alice'))
        assert CryptoManager.generate_legacy_key('alice') == expected


class TestEncryptDecrypt:
    def test_roundtrip(self):
        key = CryptoManager.derive_key('p', CryptoManager.generate_salt())
        data = '中文数据 {"website": "github.com"}'
        assert CryptoManager.decrypt_data(CryptoManager.encrypt_data(data, key), key) == data

    def test_wrong_key_fails(self):
        k1 = CryptoManager.derive_key('p1', CryptoManager.generate_salt())
        k2 = CryptoManager.derive_key('p2', CryptoManager.generate_salt())
        encrypted = CryptoManager.encrypt_data('data', k1)
        with pytest.raises(ValueError):
            CryptoManager.decrypt_data(encrypted, k2)

    def test_garbage_input_fails(self):
        key = CryptoManager.derive_key('p', CryptoManager.generate_salt())
        with pytest.raises(ValueError):
            CryptoManager.decrypt_data('not-valid-data', key)

    def test_output_differs_each_time(self):
        """Fernet 带随机 IV，同一数据两次加密输出不同"""
        key = CryptoManager.derive_key('p', CryptoManager.generate_salt())
        assert CryptoManager.encrypt_data('same', key) != CryptoManager.encrypt_data('same', key)
