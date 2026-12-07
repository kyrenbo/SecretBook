"""KeePass CSV 导入：表头别名映射 + 容错解析。

设计要点：
- KeePass 2（英文/中文）、KeePassXC 的导出表头各不相同，用别名表模糊映射
- 编码用 utf-8-sig（容忍 BOM），分隔符嗅探（, 与 ; 都常见）
- 行过滤：website/username/password 全空的行视为垃圾行跳过
- category 取 group 路径末段（"Internet/Email" → "Email"）
- 输出即 SecretBook 条目 schema（website/category/username/password/url/notes）
"""

import csv
from pathlib import Path

# 表头别名 → SecretBook 字段（小写比对，覆盖 KeePass 2 / KeePassXC / 中文版）
HEADER_ALIASES = {
    'website': ('account', 'title', '标题', '账户', '帐户', '项目'),
    'username': ('login name', 'username', 'user name', 'login', '用户名', '登录名'),
    'password': ('password', '密码'),
    'url': ('web site', 'url', '网址', '链接'),
    'notes': ('comments', 'notes', 'note', '注释', '备注'),
    'category': ('group', '分组', '组'),
}


def sniff_dialect(sample: str):
    """嗅探 CSV 方言（分隔符），失败退回默认 excel 方言"""
    try:
        return csv.Sniffer().sniff(sample, delimiters=',;\t')
    except csv.Error:
        return csv.excel


def map_headers(header: list) -> dict:
    """表头行 → {SecretBook字段: 列索引}；未识别的列忽略"""
    mapping = {}
    for col_idx, raw in enumerate(header):
        name = (raw or '').strip().lower().lstrip('\ufeff')
        for field, aliases in HEADER_ALIASES.items():
            if name in aliases and field not in mapping:
                mapping[field] = col_idx
                break
    return mapping


def _last_group_segment(group: str) -> str:
    """组路径取末段："Internet/Email" → "Email"（兼容 \\ 分隔）"""
    for sep in ('/', '\\'):
        if sep in group:
            group = group.rsplit(sep, 1)[-1]
    return group.strip()


def _cell(row: list, mapping: dict, field: str) -> str:
    """取字段单元格文本（列越界/未映射返回空串）"""
    idx = mapping.get(field)
    if idx is None or idx >= len(row):
        return ''
    return (row[idx] or '').strip()


def parse_keepass_csv(path) -> dict:
    """解析 KeePass 导出的 CSV。

    Returns:
        {'entries': [SecretBook 条目 dict...],
         'skipped': 跳过的垃圾行数,
         'columns': {字段: 表头原文}（映射成功的列）}
    Raises:
        ValueError: 文件不存在 / 缺少必需列（password 或 website 或 username 均无法识别）
    """
    path = Path(path)
    if not path.exists():
        raise ValueError(f'文件不存在: {path}')

    text = path.read_text(encoding='utf-8-sig', errors='replace')
    if not text.strip():
        raise ValueError('文件为空')

    reader = csv.reader(text.splitlines(), sniff_dialect(text[:2048]))
    rows = [row for row in reader if any((c or '').strip() for c in row)]
    if not rows:
        raise ValueError('文件没有有效行')

    mapping = map_headers(rows[0])
    for required in ('website', 'username', 'password'):
        if required not in mapping:
            raise ValueError(f'未识别出必需列「{required}」的表头，请确认是 KeePass 导出的 CSV')

    columns = {rows[0][mapping[f]].strip(): f for f in mapping}
    entries, skipped = [], 0
    seen = set()   # (website, username) 组内去重
    for row in rows[1:]:
        website = _cell(row, mapping, 'website')
        username = _cell(row, mapping, 'username')
        password = _cell(row, mapping, 'password')
        if not (website or username or password):
            skipped += 1   # 全空行
            continue
        if not website:
            website = _cell(row, mapping, 'url') or '未命名导入'
        key = (website, username)
        if key in seen:
            skipped += 1   # 组内重复，保留首个
            continue
        seen.add(key)
        entries.append({
            'website': website,
            'category': _last_group_segment(_cell(row, mapping, 'category')),
            'username': username,
            'password': password,
            'url': _cell(row, mapping, 'url'),
            'totp_secret': '',
            'notes': _cell(row, mapping, 'notes'),
        })

    return {'entries': entries, 'skipped': skipped, 'columns': columns}
