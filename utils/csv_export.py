"""CSV 明文导出（受强警告保护的高风险功能）。

安全设计：
- **公式注入防护**：以 = + - @ 开头的单元格值在导出前加单引号前缀
  （OWASP CSV Injection 推荐），防止在 Excel/WPS 中被当作公式执行
- 导出内容为**完全明文**——调用方必须先向用户展示强警告并获确认
- BOM 头（UTF-8-sig）保证 Excel 直接打开不乱码
"""

import csv
import io
from datetime import datetime

# CSV 公式注入的危险前缀（OWASP CSV Injection）
_FORMULA_PREFIXES = ('=', '+', '-', '@')

_FIELDS = ['website', 'category', 'username', 'password', 'url',
           'totp_secret', 'notes']


def sanitize_cell(value: str) -> str:
    """公式注入防护：危险前缀加单引号（OWASP 推荐做法）"""
    if value and value[0] in _FORMULA_PREFIXES:
        return f"'{value}"
    return value


def build_csv(passwords: list) -> str:
    """把密码条目列表构建为 CSV 文本（含 BOM 由调用方写文件时处理）。

    纯函数（不落盘），便于测试与复用。
    """
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator='\r\n')
    writer.writerow(_FIELDS)

    for entry in passwords:
        row = []
        for key in _FIELDS:
            row.append(sanitize_cell(str(entry.get(key, '') or '')))
        writer.writerow(row)
    return buf.getvalue()


def export_to_csv_file(passwords: list, file_path: str,
                       confirm_plaintext: bool = False) -> bool:
    """导出明文 CSV 到文件。

    Args:
        passwords: 密码条目列表
        file_path: 目标文件路径
        confirm_plaintext: 调用方是否已获用户明文导出确认
            （UI 层的强警告对话框必须为 True 才会写盘）

    Returns:
        是否成功
    """
    if not confirm_plaintext:
        raise PermissionError('明文导出必须显式确认（confirm_plaintext=True）')
    content = build_csv(passwords)
    with open(file_path, 'w', encoding='utf-8-sig', newline='') as f:
        f.write(content)
    return True
