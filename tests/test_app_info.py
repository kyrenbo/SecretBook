"""应用版本号只有一个来源（pyproject.toml）——「关于」框此前写死 v1.0。"""
import re
from pathlib import Path

from utils import app_info


def test_version_matches_pyproject():
    pyproject = Path(app_info.__file__).resolve().parent.parent / 'pyproject.toml'
    declared = re.search(r'^version\s*=\s*"([^"]+)"',
                         pyproject.read_text(encoding='utf-8'), re.MULTILINE).group(1)
    assert app_info.app_version() == declared
    assert re.fullmatch(r'\d+\.\d+\.\d+[-.\w]*', declared), declared


def test_missing_metadata_is_reported_not_raised(tmp_path, monkeypatch):
    """关于框不该因为读不到元数据把程序带崩"""
    monkeypatch.setattr(app_info, '_PYPROJECT', tmp_path / 'nope.toml')
    assert app_info.app_version() == '未知'
