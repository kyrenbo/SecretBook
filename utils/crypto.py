"""加解密核心模块。

v1.1.0 安全加固说明（相对 v1.0 的变更）:
- 加密密钥改由「登录密码」派生（v1.0 误用用户名，导致知道用户名即可解密全部数据）
- 每个用户使用独立随机盐（v1.0 所有用户共用固定盐值）
- PBKDF2-HMAC-SHA256 迭代次数由 100,000 提升至 600,000（OWASP 2023 建议）
- 登录口令校验由裸 SHA256 改为 PBKDF2 + 随机盐，并使用恒定时间比较防时序攻击
"""

import base64
import hmac
import os
from typing import Optional

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class CryptoManager:
    """加密管理器"""

    # PBKDF2 迭代次数（OWASP 2023 建议 PBKDF2-HMAC-SHA256 不低于 600,000）
    ITERATIONS = 600_000
    # v1.0 使用的旧参数，仅用于旧数据迁移
    LEGACY_ITERATIONS = 100_000
    LEGACY_SALT = b'secretbook_salt_2024'
    # 随机盐长度（字节）
    SALT_SIZE = 16

    @staticmethod
    def generate_salt() -> bytes:
        """生成密码学安全的随机盐"""
        return os.urandom(CryptoManager.SALT_SIZE)

    @staticmethod
    def _derive(password: str, salt: bytes, iterations: int) -> bytes:
        """PBKDF2-HMAC-SHA256 派生原始密钥材料"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
        )
        return kdf.derive(password.encode())

    @staticmethod
    def derive_key(password: str, salt: bytes,
                   iterations: Optional[int] = None) -> bytes:
        """由登录密码派生 Fernet 加密密钥（urlsafe base64 编码）"""
        if iterations is None:
            iterations = CryptoManager.ITERATIONS
        raw = CryptoManager._derive(password, salt, iterations)
        return base64.urlsafe_b64encode(raw)

    @staticmethod
    def hash_password(password: str, salt: bytes,
                      iterations: Optional[int] = None) -> str:
        """计算登录口令哈希（base64 字符串，不能与加密密钥混用）"""
        if iterations is None:
            iterations = CryptoManager.ITERATIONS
        raw = CryptoManager._derive(password, salt, iterations)
        return base64.b64encode(raw).decode()

    @staticmethod
    def verify_password(password: str, salt: bytes, expected_hash: str,
                        iterations: Optional[int] = None) -> bool:
        """恒定时间校验登录口令，防止时序攻击"""
        if iterations is None:
            iterations = CryptoManager.ITERATIONS
        actual = CryptoManager.hash_password(password, salt, iterations)
        return hmac.compare_digest(actual, expected_hash)

    @staticmethod
    def generate_legacy_key(username: str) -> bytes:
        """v1.0 旧密钥派生方案（用户名 + 固定盐 + 10 万次迭代）。

        存在安全缺陷，仅用于登录时迁移旧数据，请勿在新数据上使用。
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=CryptoManager.LEGACY_SALT,
            iterations=CryptoManager.LEGACY_ITERATIONS,
        )
        raw = kdf.derive(username.encode())
        return base64.urlsafe_b64encode(raw)

    @staticmethod
    def encrypt_data(data: str, key: bytes) -> str:
        """加密数据（Fernet 自带 HMAC 完整性校验）"""
        f = Fernet(key)
        encrypted_data = f.encrypt(data.encode())
        return base64.urlsafe_b64encode(encrypted_data).decode()

    @staticmethod
    def decrypt_data(encrypted_data: str, key: bytes) -> str:
        """解密数据，失败时抛出 ValueError"""
        try:
            f = Fernet(key)
            decoded_data = base64.urlsafe_b64decode(encrypted_data.encode())
            decrypted_data = f.decrypt(decoded_data)
            return decrypted_data.decode()
        except Exception:
            raise ValueError("解密失败，密码可能不正确") from None
