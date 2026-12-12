"""应用元信息。版本号只有一个来源：pyproject.toml（仓库里没有 __version__）。"""
from __future__ import annotations

import re
from pathlib import Path

_PYPROJECT = Path(__file__).resolve().parent.parent / 'pyproject.toml'
_VERSION_RE = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)
UNKNOWN = '未知'


def app_version() -> str:
    """当前版本号；拿不到元数据时返回「未知」而不是抛异常（关于框不该把程序带崩）"""
    try:
        text = _PYPROJECT.read_text(encoding='utf-8')
    except OSError:
        return UNKNOWN
    match = _VERSION_RE.search(text)
    return match.group(1) if match else UNKNOWN
