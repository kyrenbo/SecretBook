"""全量守口：ui/ 下每一处 t('字面量') 的文案都必须在 en 表登记。

前几轮的守口（TestMenuCoverage、TestRound3Coverage …）用的是手写 key 清单，
清单之外的调用管不到——「取消」「显示/隐藏」就这样漏在表外，切到英文后仍是中文。
这里不维护清单：直接从源码把 t('…') 的字面量参数读出来，逐条对照 en 表。
以后任何人在这 7 个已接入翻译的文件里新增文案而忘了登记，这里会红。
"""
import ast
import re
from pathlib import Path
from typing import ClassVar

from utils.i18n import LOCALES

ROOT = Path(__file__).resolve().parent.parent
CJK = re.compile(r'[\u4e00-\u9fff]')


def literal_t_keys(path: Path) -> list[tuple[int, str]]:
    """文件里所有 t('字面量') 调用的 (行号, 文案)。只认字面量参数。"""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == 't' and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            out.append((node.lineno, node.args[0].value))
    return out


class TestEveryLiteralTIsRegistered:
    """已接入翻译的界面文件里，t('…') 用到的每一条文案都在 en 表里"""

    FILES: ClassVar[list[str]] = [
        'ui/components/menu_manager.py', 'ui/components/toolbar.py',
        'ui/csv_warning_dialog.py', 'ui/health_dialog.py',
        'ui/password_dialog.py', 'ui/security_log_dialog.py', 'ui/stats_dialog.py',
    ]

    def test_all_literal_t_keys_are_in_en_table(self):
        missing = []
        for rel in self.FILES:
            for lineno, key in literal_t_keys(ROOT / rel):
                if key not in LOCALES['en']:
                    missing.append(f'{rel}:{lineno} {key!r}')
        assert not missing, (
            '这些 t() 文案没有登记到 en 表，切到英文后会回退显示中文:\n  '
            + '\n  '.join(missing)
        )

    def test_the_scan_actually_finds_calls(self):
        """守住守口本身：扫描必须真的读到了调用，否则上面那条会静默变绿"""
        total = sum(len(literal_t_keys(ROOT / rel)) for rel in self.FILES)
        assert total >= 70, f'只扫到 {total} 处 t() 调用，扫描逻辑可能失效了'

    def test_no_chinese_left_in_en_values(self):
        """en 表的值不能含中文（宁缺毋假：没翻译就不登记，回退中文）"""
        bad = [k for k, v in LOCALES['en'].items() if CJK.search(v)]
        assert not bad, f'en 表的译文里还有中文: {bad}'
