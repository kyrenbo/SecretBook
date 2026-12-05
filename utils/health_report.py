"""密码库健康扫描（只读统计，不修改任何数据）。

三类风险：
- 弱密码：强度评分 ≤ 1（极弱/弱），复用 evaluate_strength 的判定
- 重复密码：同一明文密码出现在多个条目
- 跨站复用：同一明文密码用于不同的网站/应用（最危险——一处泄露处处沦陷）

健康分 = 100 - 弱密码×15 - 复用组×10，clamp 到 0-100。
"""

from datetime import datetime
from typing import Optional

from utils.password_tools import evaluate_strength

# 权重（每出现一个扣多少分）
WEAK_PENALTY = 15
REUSED_GROUP_PENALTY = 10
STALE_PENALTY = 5


# 密码年龄阈值：超过 90 天建议更换
PASSWORD_AGE_LIMIT_DAYS = 90


def _entry_age_days(entry: dict, now: Optional[datetime] = None) -> Optional[int]:
    """条目密码的已用天数（基于 updated_at 或 created_at）；无时间戳返回 None"""
    now = now or datetime.now()
    stamp = entry.get('updated_at') or entry.get('created_at')
    if not stamp:
        return None
    try:
        then = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    return max(0, (now - then).days)


def get_password_age_report(passwords: list, now: Optional[datetime] = None,
                            limit_days: int = PASSWORD_AGE_LIMIT_DAYS) -> list:
    """返回超龄密码清单：[(条目, 已用天数)...] 按天数降序"""
    now = now or datetime.now()
    out = []
    for entry in passwords:
        age = _entry_age_days(entry, now=now)
        if age is not None and age > limit_days:
            out.append((entry, age))
    out.sort(key=lambda pair: -pair[1])
    return out


def scan_password_health(passwords: list) -> dict:
    """扫描密码库健康状况。

    Args:
        passwords: get_user_passwords() 返回的明文条目列表

    Returns:
        {
            'total': 条目总数,
            'health_score': 0-100,
            'weak': [ (条目, 强度结果) ... ],          # 按强度升序
            'reused': [ {'password': 明文, 'entries': [条目...], 'cross_site': bool} ... ],
            'issues_count': 弱密码数 + 复用组数,
        }
    """
    total = len(passwords)
    weak = []
    for entry in passwords:
        result = evaluate_strength(entry.get('password', ''))
        if result['score'] <= 1:
            weak.append((entry, result))
    # 弱密码按分数升序（最差的排前面）
    weak.sort(key=lambda pair: pair[1]['score'])

    # 按明文密码分组，找复用
    by_password = {}
    for entry in passwords:
        pwd = entry.get('password', '')
        if pwd:
            by_password.setdefault(pwd, []).append(entry)
    reused = []
    for pwd, entries in by_password.items():
        if len(entries) < 2:
            continue
        sites = {e.get('website', '') for e in entries}
        reused.append({
            'password': pwd,
            'entries': entries,
            'cross_site': len(sites) > 1,
        })
    # 跨站复用排前面（更危险）
    reused.sort(key=lambda g: (not g['cross_site'], -len(g['entries'])))

    reused_groups = len(reused)
    stale = get_password_age_report(passwords)
    score = max(0, min(100, 100 - len(weak) * WEAK_PENALTY - reused_groups * REUSED_GROUP_PENALTY
                       - len(stale) * STALE_PENALTY))

    return {
        'total': total,
        'health_score': score,
        'weak': weak,
        'reused': reused,
        'stale': stale,
        'issues_count': len(weak) + reused_groups + len(stale),
    }
