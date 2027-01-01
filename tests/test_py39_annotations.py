"""Python 3.9 兼容守口——把 #72 的崩法钉住。

#72（真实事故）：session_guard.py 没有 `from __future__ import annotations`，
函数签名写了 `str | None`（PEP 604 联合类型）——注解在 def 时求值，Python 3.9
直接 TypeError，桌面版启动即崩。CI 的 3.9 矩阵没抓到：它不装 PySide6，桌面入口
的 import 链不在测试覆盖里。

本守口用 ast 静态扫描同款形态：**没有** future import 的文件里，模块/类级注解
与函数签名不得出现 `X | Y`（运行时会求值的写法）。函数体内的变量注解不求值，
不算违规。修复方式二选一：加 `from __future__ import annotations`，或改回
`Optional[X]`。
"""
import ast
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parent.parent

# 扫描范围：一切会被桌面版/CLI 导入的源码；测试文件在 CI 的 3.9 矩阵里真跑，也纳入
TARGETS = [*(ROOT / 'ui').rglob('*.py'), *(ROOT / 'utils').rglob('*.py'),
           *(ROOT / 'handlers').rglob('*.py'), ROOT / 'main.py', ROOT / 'main_web.py',
           *(ROOT / 'tests').rglob('*.py')]


def _union_annotations(tree: ast.Module) -> list:
    """收集「会在运行时求值」的 X | Y 注解：返回 [(行号, 描述)]"""
    found = []

    def check(node, attr):
        ann = getattr(node, attr, None)
        if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
            found.append((getattr(node, 'lineno', 0), f'{attr} 注解含 X | Y'))

    def walk(node, in_function):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.AnnAssign):
                # 模块/类级注解在求值；函数体内的变量注解不求值（PEP 526）
                if not in_function:
                    check(child, 'annotation')
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for a in (*child.args.args, *child.args.kwonlyargs, *child.args.posonlyargs):
                    check(a, 'annotation')
                if child.args.vararg:
                    check(child.args.vararg, 'annotation')
                if child.args.kwarg:
                    check(child.args.kwarg, 'annotation')
                check(child, 'returns')
                walk(child, True)
                continue
            walk(child, in_function or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))

    walk(tree, False)
    return found


def _scan() -> dict:
    violations = {}
    for f in TARGETS:
        if not f.exists():
            continue
        src = f.read_text(encoding='utf-8')
        if 'from __future__ import annotations' in src:
            continue   # 注解全为字符串，3.9 不会求值
        tree = ast.parse(src)
        hits = _union_annotations(tree)
        if hits:
            violations[str(f.relative_to(ROOT))] = hits
    return violations


class TestPy39AnnotationCompat:
    violations: ClassVar[dict] = {}

    @classmethod
    def setup_class(cls):
        cls.violations = _scan()

    def test_no_runtime_evaluated_pep604_annotations(self):
        assert not self.violations, (
            '以下文件在没有 future import 的情况下使用了 X | Y 注解'
            '（Python 3.9 上 def/class 时即 TypeError——#72 的崩法）：'
            + '；'.join(f'{f} L{line} {what}' for f, hits in self.violations.items()
                        for line, what in hits))
