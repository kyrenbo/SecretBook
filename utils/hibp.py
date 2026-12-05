"""Have I Been Pwned 泄露查询（k-匿名模型，纯标准库实现）。

k-匿名隐私模型：
1. 密码取 SHA-1，只发送**前 5 个字符**给 HIBP API
2. API 返回所有匹配该前缀的哈希后缀（数百条）
3. **完整哈希永远不离开本机**——比对在本地完成
HIBP 无法从 5 字符前缀反推出任何具体密码。

API：https://api.pwnedpasswords.com/range/{prefix}
    返回文本行："后缀35位:出现次数"
"""

import hashlib
import urllib.request
from typing import Optional

API_BASE = 'https://api.pwnedpasswords.com/range/'
USER_AGENT = 'SecretBook-TOTP-Check'
REQUEST_TIMEOUT = 10


def sha1_hex(password: str) -> str:
    """密码的 SHA-1 十六进制大写（HIBP 使用 SHA-1 大写格式）"""
    return hashlib.sha1(password.encode('utf-8')).hexdigest().upper()


def fetch_range(prefix: str, timeout: int = REQUEST_TIMEOUT) -> dict:
    """查询哈希前缀（5 字符）对应的全部后缀与出现次数。

    Returns:
        {后缀(35位大写): 出现次数}
    Raises:
        ValueError: prefix 非法
        urllib.error.URLError / OSError: 网络不可得
    """
    if not isinstance(prefix, str) or not (len(prefix) == 5 and prefix.isalnum()
                                           and prefix == prefix.upper()):
        raise ValueError('prefix 必须是 5 位大写字母数字')
    req = urllib.request.Request(
        API_BASE + prefix, headers={'User-Agent': USER_AGENT,
                                    'Add-Padding': 'true'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode('utf-8', errors='replace')

    out = {}
    for line in body.splitlines():
        line = line.strip()
        if not line or ':' not in line:
            continue
        suffix, _, count = line.partition(':')
        try:
            out[suffix.upper()] = int(count)
        except ValueError:
            continue
    return out


def check_password(password: str, fetcher=fetch_range) -> dict:
    """检查密码是否出现在已知泄露库（k-匿名）。

    Args:
        password: 待检密码（明文，仅在本地用于计算哈希前缀）
        fetcher: 前缀查询函数（默认联网实现，测试可注入 mock）

    Returns:
        {'pwned': bool, 'count': 出现次数（未泄露为 0）, 'prefix': 5字符前缀}
    """
    full = sha1_hex(password)
    prefix, suffix = full[:5], full[5:]
    ranges = fetcher(prefix)
    count = ranges.get(suffix, 0)
    return {'pwned': count > 0, 'count': count, 'prefix': prefix}
