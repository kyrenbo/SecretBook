"""密码生成与强度评估工具。

设计要点：
- 生成使用 `secrets` 模块（密码学安全随机源），禁止 `random`
- 强度评估采用熵估算 + 常见模式检测（键盘序列/重复/常见密码），
  参考 NIST SP 800-63B 的思路：长度优先、不强制复杂度组合
"""

import math
import secrets
import string

# 字符集定义
CHARSETS = {
    'lower': string.ascii_lowercase,
    'upper': string.ascii_uppercase,
    'digits': string.digits,
    'symbols': '!@#$%^&*()-_=+[]{};:,.<>?',
}
# 易混淆字符（肉眼难分辨：0/O、1/l/I、| 等）
AMBIGUOUS = set('0O1lI|`\'"')

# 键盘序列与常见弱模式（评估用，小而精）
_KEYBOARD_SEQUENCES = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm', '1234567890', 'abcdefghijklmnopqrstuvwxyz']
_COMMON_PASSWORDS = {
    '123456', 'password', '12345678', 'qwerty', '111111', '123123',
    'abc123', '000000', 'iloveyou', 'admin', 'password1', '666666',
    '88888888', 'a123456', '123qwe', '1q2w3e4r', 'qwerty123', 'admin123',
}

# 强度等级
STRENGTH_LEVELS = ['极弱', '弱', '中', '强', '极强']


def generate_password(length: int = 16,
                      use_upper: bool = True,
                      use_lower: bool = True,
                      use_digits: bool = True,
                      use_symbols: bool = True,
                      exclude_ambiguous: bool = True) -> str:
    """生成密码学安全的随机密码。

    Args:
        length: 密码长度（8-128）
        use_upper/use_lower/use_digits/use_symbols: 字符集开关
        exclude_ambiguous: 排除易混淆字符（0O1lI 等）

    Returns:
        长度恰为 length 的密码；**每个启用的字符集至少出现一位**——
        勾了数字却整串无数字是生成器的失职（旧前端实现有此保底，
        后端重写时丢了，见 tests/test_password_tools.py 的守口）

    Raises:
        ValueError: 参数不合法或所有字符集被关闭
    """
    if not isinstance(length, int) or not (8 <= length <= 128):
        raise ValueError('密码长度必须在 8-128 之间')

    pools = []
    for enabled, name in ((use_lower, 'lower'), (use_upper, 'upper'),
                          (use_digits, 'digits'), (use_symbols, 'symbols')):
        if enabled:
            chars = CHARSETS[name]
            if exclude_ambiguous:
                chars = ''.join(c for c in chars if c not in AMBIGUOUS)
            if chars:
                pools.append(chars)

    if not pools:
        raise ValueError('至少需要启用一个字符集')

    # 每个启用的字符集保底一位，剩余位从全池采样；密码学安全洗牌，
    # 避免保底字符固定在开头形成可识别模式
    rng = secrets.SystemRandom()
    chars_out = [secrets.choice(chars) for chars in pools]
    pool = ''.join(pools)
    chars_out += [secrets.choice(pool) for _ in range(length - len(pools))]
    rng.shuffle(chars_out)
    return ''.join(chars_out)


def _has_sequence(text: str, min_len: int = 4) -> bool:
    """检测键盘/字母/数字连续序列（正向或反向）"""
    low = text.lower()
    for seq in _KEYBOARD_SEQUENCES:
        for i in range(len(seq) - min_len + 1):
            chunk = seq[i:i + min_len]
            if chunk in low or chunk[::-1] in low:
                return True
    return False


def _char_variety(password: str) -> int:
    """使用的字符类别数（小写/大写/数字/符号）"""
    has = [any(c.islower() for c in password),
           any(c.isupper() for c in password),
           any(c.isdigit() for c in password),
           any(not c.isalnum() for c in password)]
    return sum(has)


def _pool_size(password: str) -> int:
    """按实际使用的类别估算字符池大小"""
    size = 0
    if any(c.islower() for c in password):
        size += 26
    if any(c.isupper() for c in password):
        size += 26
    if any(c.isdigit() for c in password):
        size += 10
    if any(not c.isalnum() for c in password):
        size += 32
    return max(size, 1)


def evaluate_strength(password: str) -> dict:
    """评估密码强度。

    Returns:
        {
          'score': 0-4（极弱/弱/中/强/极强）,
          'label': 中文等级,
          'entropy': 熵估算（bit）,
          'suggestions': 改进建议列表（强密码为空列表）,
        }
    """
    if not password:
        return {'score': 0, 'label': STRENGTH_LEVELS[0], 'entropy': 0,
                'suggestions': ['密码不能为空']}

    suggestions = []
    # 熵 = 长度 × log2(字符池)
    entropy = len(password) * math.log2(_pool_size(password))

    score = 0
    # 常见密码直接判极弱
    if password.lower() in _COMMON_PASSWORDS:
        return {'score': 0, 'label': STRENGTH_LEVELS[0], 'entropy': 0,
                'suggestions': ['这是常见弱密码，极易被字典攻击破解']}

    # 键盘序列惩罚
    if _has_sequence(password):
        entropy -= 15
        suggestions.append('避免键盘连续序列（如 qwerty、1234）')

    # 重复字符惩罚
    unique_ratio = len(set(password)) / len(password)
    if unique_ratio < 0.5:
        entropy -= 10
        suggestions.append('重复字符过多')

    # 长度分档（NIST 思路：长度优先）
    length = len(password)
    if length < 8:
        suggestions.append('长度至少 8 位，建议 12 位以上')
    elif length < 12:
        suggestions.append('建议 12 位以上')
    elif length >= 16:
        entropy += 5

    # 类别分档
    variety = _char_variety(password)
    if variety == 1:
        suggestions.append('混合大小写字母、数字和符号')
    elif variety == 2:
        suggestions.append('可加入更多字符类别（大小写/数字/符号）')

    # 综合评分：以熵为主轴
    if entropy >= 100:
        score = 4
    elif entropy >= 70:
        score = 3
    elif entropy >= 45:
        score = 2
    elif entropy >= 28:
        score = 1
    else:
        score = 0

    score = max(0, min(4, score))
    return {'score': score, 'label': STRENGTH_LEVELS[score],
            'entropy': round(max(entropy, 0)), 'suggestions': suggestions}


class GeneratorHistory:
    """密码生成历史（会话内存态，绝不落盘——落盘违反本项目安全原则）。

    供生成对话框「换一个」前暂存候选：生成多次后可回选之前出现的候选。
    """

    def __init__(self, max_entries: int = 12):
        self._items: list[str] = []
        self._max = max(1, max_entries)

    def add(self, password: str) -> bool:
        """压入一个候选（去重提升到最新）。空串忽略。返回是否新增"""
        if not password:
            return False
        if password in self._items:
            self._items.remove(password)
            self._items.insert(0, password)
            return False
        self._items.insert(0, password)
        self._items = self._items[:self._max]
        return True

    def items(self) -> list:
        """候选列表副本（最新在前）"""
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)

    @staticmethod
    def mask(password: str) -> str:
        """安全显示掩码：首末字符保留，中间打码（旁窥不可读）"""
        if not password:
            return ''
        if len(password) <= 2:
            return '*' * len(password)
        return f'{password[0]}{"*" * (len(password) - 2)}{password[-1]}'
