"""版本号一致性守口——main.py QApplication 元数据与 pyproject 两处手动同步，防漂移"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_RE = re.compile(r'[\'"](\d+\.\d+\.\d+)[\'"]')


def _pyproject_version() -> str:
    text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    match = re.search(r'^version = "([^"]+)"', text, re.M)
    assert match, 'pyproject.toml 缺 version 字段'
    return match.group(1)


def _main_py_version() -> str:
    text = (ROOT / 'main.py').read_text(encoding='utf-8')
    match = re.search(r'setApplicationVersion\((.+?)\)', text)
    assert match, 'main.py 缺 setApplicationVersion 调用'
    found = VERSION_RE.search(match.group(1))
    assert found, 'main.py 版本值不是 x.y.z 形式'
    return found.group(1)


def test_versions_in_sync():
    assert _pyproject_version() == _main_py_version(), (
        f'版本号漂移：pyproject={_pyproject_version()} '
        f'main.py={_main_py_version()}——发版时两处必须一起改')


def test_version_is_triple():
    """x.y.z 形式（应用元数据/打包工具都依赖）"""
    for v in (_pyproject_version(), _main_py_version()):
        assert len(v.split('.')) == 3
