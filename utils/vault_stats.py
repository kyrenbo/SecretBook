"""密码库统计（只读聚合，供工具菜单统计卡片展示）。

复用 evaluate_strength 与 health_report 的年龄判定，保持口径一致。
"""

from datetime import datetime, timedelta
from typing import Optional

from utils.health_report import PASSWORD_AGE_LIMIT_DAYS, _entry_age_days
from utils.password_tools import evaluate_strength

RECENT_WINDOW_DAYS = 7


def get_vault_stats(passwords: list, now: Optional[datetime] = None) -> dict:
    """聚合密码库统计。

    Returns:
        {
            'total': 总条数,
            'avg_score': 平均强度分（0-4，保留 1 位小数；空库 None）,
            'strong_count': 强度 ≥3 的条数,
            'weak_count': 强度 ≤1 的条数,
            'stale_count': 超 90 天未更换的条数（口径同健康报告）,
            'recent_count': 最近 7 天新增/更新的条数,
        }
    """
    now = now or datetime.now()
    total = len(passwords)
    if total == 0:
        return {'total': 0, 'avg_score': None, 'strong_count': 0,
                'weak_count': 0, 'stale_count': 0, 'recent_count': 0}

    scores = [evaluate_strength(e.get('password', ''))['score']
              for e in passwords]
    strong = sum(1 for s in scores if s >= 3)
    weak = sum(1 for s in scores if s <= 1)
    avg = round(sum(scores) / total, 1)

    stale = sum(
        1 for e in passwords
        if (age := _entry_age_days(e, now=now)) is not None
        and age > PASSWORD_AGE_LIMIT_DAYS)

    window = now - timedelta(days=RECENT_WINDOW_DAYS)
    recent = 0
    for e in passwords:
        stamp = e.get('updated_at') or e.get('created_at')
        if not stamp:
            continue
        try:
            if datetime.fromisoformat(str(stamp)) >= window:
                recent += 1
        except ValueError:
            continue

    return {
        'total': total,
        'avg_score': avg,
        'strong_count': strong,
        'weak_count': weak,
        'stale_count': stale,
        'recent_count': recent,
    }
