"""Python 3.9 兼容守口：注解不能在模块导入期求值成 3.10 才有的写法。

背景：README 声明支持 3.9+。`X | None`（PEP 604）在 3.10 起才可用，而模块若没有
`from __future__ import annotations`，函数签名里的注解会在**定义时**立即求值——
`utils/session_guard.py` 曾因此在 3.9 上 `import` 即崩（同一类问题在 main_web.py 上
修过一次，漏了这个文件）。

CI 的桌面任务长期只跑 3.12：注解在 3.12 上合法，所以一直是绿的。

做法：不依赖真实的 3.9 解释器，而是按 3.9 的语法解析全部源码，再用 AST 找出
「没有 future 导入、却把 `X | Y` 写在会被立即求值的位置」的注解。
`tools/import_all_qt_modules.py` 负责在真实 3.9 上逐个导入，两者互补。
"""
from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

ROOT = Path(__file__).resolve().parent.parent
SKIP_PARTS = {'.venv', 'venv', 'build', 'dist', '.git', '__pycache__', 'tests', 'tools', 'smoke_ui.py'}


def _source_files() -> list[Path]:
    return sorted(
        p for p in ROOT.rglob('*.py')
        if not any(part in SKIP_PARTS for part in p.relative_to(ROOT).parts)
    )


def _has_future_annotations(tree: ast.Module) -> bool:
    return any(
        isinstance(n, ast.ImportFrom) and n.module == '__future__'
        and any(a.name == 'annotations' for a in n.names)
        for n in tree.body
    )


def _is_bare_union(node: ast.expr | None) -> bool:
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)


def _eager_union_annotations(tree: ast.Module) -> list[int]:
    """返回会在定义时立即求值的 `X | Y` 注解所在行号。"""
    lines: list[int] = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params = list(n.args.args) + list(n.args.kwonlyargs)
            if n.args.vararg:
                params.append(n.args.vararg)
            if n.args.kwarg:
                params.append(n.args.kwarg)
            for a in params:
                if _is_bare_union(a.annotation):
                    lines.append(n.lineno)
            if _is_bare_union(n.returns):
                lines.append(n.lineno)
        elif isinstance(n, ast.AnnAssign) and _is_bare_union(n.annotation):
            lines.append(n.lineno)
    return lines


@pytest.mark.parametrize('path', _source_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_parses_under_py39_grammar(path: Path):
    """全部源码按 3.9 语法可解析（逮住 match 语句、括号内多上下文管理器等）。"""
    ast.parse(path.read_text(encoding='utf-8'), feature_version=(3, 9))


@pytest.mark.parametrize('path', _source_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_eager_pep604_union(path: Path):
    """没有 future 导入的模块，不得把 `X | Y` 写在会立即求值的注解位置。"""
    tree = ast.parse(path.read_text(encoding='utf-8'), feature_version=(3, 9))
    if _has_future_annotations(tree):
        pytest.skip('module defers annotation evaluation')
    offenders = _eager_union_annotations(tree)
    assert not offenders, (
        f'{path.relative_to(ROOT)} 第 {offenders} 行的 `X | Y` 注解会在导入期求值，'
        f'在 Python 3.9 上抛 TypeError。'
        f'在该文件顶部加 `from __future__ import annotations`，或改用 Optional[X] / Union[X, Y]。'
    )
