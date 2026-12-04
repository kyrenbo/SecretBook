"""TOTP 两步验证码生成（RFC 6238，基于 HMAC-SHA1 的一次性密码）。

纯标准库实现（hmac + struct + base32），无第三方依赖。
算法正确性由 RFC 6238 附录 B 官方测试向量锁定（tests/test_totp.py）。
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Optional


class SecretFormatError(ValueError):
    """TOTP 密钥不是合法的 Base32 编码"""


def normalize_secret(secret: str) -> bytes:
    """清理并 Base32 解码密钥。

    兼容常见粘贴格式：去空格、去连字符、转大写、补 padding。
    """
    cleaned = secret.strip().replace(' ', '').replace('-', '').upper()
    if not cleaned:
        raise SecretFormatError('密钥为空')
    allowed = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ234567')
    if not cleaned or any(c not in allowed for c in cleaned):
        raise SecretFormatError(f'密钥含非 Base32 字符: {cleaned[:4]}...')
    padding = '=' * (-len(cleaned) % 8)
    try:
        return base64.b32decode(cleaned + padding)
    except Exception as e:
        raise SecretFormatError(f'Base32 解码失败: {e}') from None


def generate_totp(secret: 'str | bytes', timestamp: Optional[float] = None,
                  period: int = 30, digits: int = 6) -> str:
    """生成当前（或指定时刻）的 TOTP 验证码。

    Args:
        secret: Base32 编码密钥（str，兼容空格/连字符粘贴格式），
                或原始密钥字节（bytes，RFC 测试向量场景）
        timestamp: Unix 时间戳（None=当前时间），测试用
        period: 时间窗口秒数（RFC 6238 默认 30）
        digits: 验证码位数（6 或 8）

    Returns:
        零填充的数字验证码字符串
    """
    if digits not in (6, 8):
        raise ValueError('验证码位数只能是 6 或 8')
    key = secret if isinstance(secret, bytes) else normalize_secret(secret)
    counter = int(timestamp if timestamp is not None else time.time()) // period
    return _hotp(key, counter, digits=digits)


def _hotp(key: bytes, counter: int, digits: int = 6) -> str:
    """RFC 4226 HOTP：HMAC-SHA1 + 动态截断"""
    msg = struct.pack('>Q', counter)                       # 8 字节大端计数器
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F                             # 最后一字节低 4 位定偏移
    code_int = struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10 ** digits)).zfill(digits)


def seconds_remaining(period: int = 30,
                      timestamp: Optional[float] = None) -> int:
    """当前窗口剩余秒数（UI 倒计时条用）"""
    now = timestamp if timestamp is not None else time.time()
    return period - int(now) % period


def generate_random_secret(length: int = 20) -> str:
    """生成随机 Base32 密钥（绑定站点时使用，RFC 建议至少 20 字节熵源）"""
    raw = secrets.token_bytes(length)
    return base64.b32encode(raw).decode().rstrip('=')
