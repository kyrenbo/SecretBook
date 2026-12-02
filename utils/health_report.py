"""密码库健康扫描（只读统计，不修改任何数据）。

三类风险：
- 弱密码：强度评分 ≤ 1（极弱/弱），复用 evaluate_strength 的判定
- 重复密码：同一明文密码出现在多个条目
- 跨站复用：同一明文密码用于不同的网站/应用（最危险——一处泄露处处沦陷）

健康分 = 100 - 弱密码×15 - 复用组×10，clamp 到 0-100。
"""

from utils.password_tools import evaluate_strength

# 权重（每出现一个扣多少分）
WEAK_PENALTY = 15
REUSED_GROUP_PENALTY = 10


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
    score = max(0, min(100, 100 - len(weak) * WEAK_PENALTY - reused_groups * REUSED_GROUP_PENALTY))

    return {
        'total': total,
        'health_score': score,
        'weak': weak,
        'reused': reused,
        'issues_count': len(weak) + reused_groups,
    }
