"""把所有依赖 Qt 的非测试模块逐个导入一遍。

用途：注解写法（如 3.10 才有的 `X | None`）、循环导入这类问题在导入期就暴露，
不需要构造窗口，也不受各测试文件自己的收集条件影响。

    QT_QPA_PLATFORM=offscreen python tools/import_all_qt_modules.py

任何模块导入失败都以非零退出码结束，CI 据此判红。
"""
from __future__ import annotations

import importlib
import os
import pathlib
import sys

# 只在显式要求时不创建窗口；CI 与无显示环境设 QT_QPA_PLATFORM=offscreen
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE_DIRS = ("ui", "utils")


def module_names() -> list[str]:
    names = []
    for d in PACKAGE_DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.py")):
            if p.stem == "__init__":
                continue
            rel = p.relative_to(ROOT).with_suffix("")
            names.append(".".join(rel.parts))
    return names


def main() -> int:
    sys.path.insert(0, str(ROOT))
    names = module_names()
    failed = []
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as exc:  # 导入期任何异常都要报出来，不能让某个模块静默漏检
            failed.append((name, f"{type(exc).__name__}: {exc}"))
    print(f"Python {sys.version.split()[0]}: imported {len(names) - len(failed)}/{len(names)} Qt-dependent modules")
    for name, err in failed:
        print(f"  FAILED {name}: {err}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
