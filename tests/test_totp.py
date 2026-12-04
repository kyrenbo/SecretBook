"""TOTP 单元测试——用 RFC 6238 附录 B 官方测试向量锁定算法正确性。

官方向量（SHA1，密钥为 ASCII "12345678901234567890"，8 位码）：
    T=59        → 94287082
    T=1111111109 → 07081804
    T=1111111111 → 14050471
    T=1234567896 → 89005924
    T=2000000000 → 69279037
    T=20000000000 → 65353130
6 位码取其后 6 位。
"""
import pytest

from utils.totp import (
    SecretFormatError,
    generate_random_secret,
    generate_totp,
    normalize_secret,
    seconds_remaining,
)

RFC_SECRET = b'12345678901234567890'   # RFC 原文定义为 ASCII 字节序列（非 Base32）


class TestRfc6238Vectors:
    """官方测试向量：算法正确性的金标准"""

    @pytest.mark.parametrize('timestamp,expected8', [
        (59, '94287082'),
        (1111111109, '07081804'),
        (1111111111, '14050471'),
        (1234567896, '89005924'),
        (2000000000, '69279037'),
        (20000000000, '65353130'),
    ])
    def test_rfc_vectors(self, timestamp, expected8):
        code = generate_totp(RFC_SECRET, timestamp=timestamp, digits=8)
        assert code == expected8

    def test_6_digit_is_suffix_of_8_digit(self):
        assert generate_totp(RFC_SECRET, timestamp=59, digits=6) == '287082'


class TestNormalizeSecret:
    def test_paste_formats_equivalent(self):
        """空格/连字符/小写粘贴格式全部归一"""
        canonical = normalize_secret('JBSWY3DPEHPK3PXP')
        assert normalize_secret('jbsw y3dp ehpk 3pxp') == canonical
        assert normalize_secret('JBSW-Y3DP-EHPK-3PXP') == canonical

    def test_rejects_non_base32(self):
        for bad in ('12345', 'hello world!!', ''):
            with pytest.raises(SecretFormatError):
                normalize_secret(bad)

    def test_padding_added(self):
        """非 8 倍数长度自动补 padding（JBSWY3DP 是合法 7 字符 Base32）"""
        assert normalize_secret('JBSWY3DP') == b'Hello'


class TestGenerateTotp:
    def test_window_deterministic(self):
        """同一窗口内两次生成结果一致（窗口起点 + 窗口末秒）"""
        t = 1699999980   # 30s 窗口起点（1699999980 % 30 == 0）
        assert generate_totp('JBSWY3DPEHPK3PXP', timestamp=t) == \
            generate_totp('JBSWY3DPEHPK3PXP', timestamp=t + 29)

    def test_different_window_different_code(self):
        """相邻两个窗口的码不同（验证窗口确实生效）"""
        c1 = generate_totp('JBSWY3DPEHPK3PXP', timestamp=1699999980)
        c2 = generate_totp('JBSWY3DPEHPK3PXP', timestamp=1700000010)   # 下一窗口
        assert c1 != c2

    def test_digits_validation(self):
        import pytest
        with pytest.raises(ValueError):
            generate_totp('JBSWY3DPEHPK3PXP', digits=7)

    def test_bad_secret_raises_clear_error(self):
        with pytest.raises(SecretFormatError):
            generate_totp('not-base32-!!')


class TestHelpers:
    def test_seconds_remaining_bounds(self):
        assert 1 <= seconds_remaining(period=30, timestamp=1700000015) <= 30
        assert seconds_remaining(period=30, timestamp=1699999980) == 30   # 窗口起点

    def test_random_secret_roundtrip(self):
        secret = generate_random_secret()
        assert len(secret) == 32                       # 20 字节 → 32 字符 Base32
        assert normalize_secret(secret)                # 可解码


class TestSecondsRemainingEdge:
    def test_boundary(self):
        assert seconds_remaining(period=30, timestamp=1700000009) == 1    # 窗口末 1 秒
