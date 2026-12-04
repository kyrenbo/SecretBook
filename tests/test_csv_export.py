"""CSV 明文导出测试：公式注入防护 / 转义正确性 / 确认门禁"""
import pytest

from utils.csv_export import build_csv, export_to_csv_file, sanitize_cell


class TestSanitizeCell:
    def test_formula_prefixes_get_quote(self):
        """= + - @ 开头的值必须加单引号前缀（OWASP CSV Injection）"""
        for prefix in ('=', '+', '-', '@'):
            assert sanitize_cell(f'{prefix}cmd|/c calc') == f"'{prefix}cmd|/c calc"

    def test_safe_values_untouched(self):
        assert sanitize_cell('normal_value') == 'normal_value'
        assert sanitize_cell('a=b in middle') == 'a=b in middle'   # 非开头不处理
        assert sanitize_cell('') == ''

    def test_injection_scenario_excel_safe(self):
        """注入样例导出后，Excel 打开时不会被当公式执行（值以引号开头）"""
        csv_text = build_csv([{'website': '=HYPERLINK("http://evil")', 'username': 'u',
                               'password': 'p', 'category': '', 'url': '',
                               'totp_secret': '', 'notes': ''}])
        data_line = csv_text.splitlines()[1]
        assert data_line.startswith('"\'=HYPERLINK')


class TestBuildCsv:
    def test_header_and_row_count(self):
        entries = [{'website': f's{i}', 'username': 'u', 'password': 'p',
                    'category': '', 'url': '', 'totp_secret': '', 'notes': ''}
                   for i in range(3)]
        csv_text = build_csv(entries)
        lines = csv_text.splitlines()
        assert len(lines) == 4   # 表头 + 3 行
        assert lines[0].startswith('"website"')

    def test_comma_and_quote_escaped(self):
        """含逗号/引号/换行的值被 QUOTE_ALL 正确转义"""
        csv_text = build_csv([{'website': 'a,b"site', 'username': 'u',
                               'password': 'p', 'category': '', 'url': '',
                               'totp_secret': '', 'notes': 'line1\nline2'}])
        # 仍解析为 2 行（表头 + 1 数据行），字段内换行被引号保护
        import csv as csv_mod
        import io
        rows = list(csv_mod.reader(io.StringIO(csv_text)))
        assert len(rows) == 2
        assert rows[1][0] == 'a,b"site'
        assert 'line1\nline2' in rows[1][6]

    def test_crlf_line_terminator(self):
        """Excel 友好的 CRLF 行尾"""
        csv_text = build_csv([])
        assert '\r\n' in csv_text

    def test_missing_fields_default_empty(self):
        import csv as csv_mod
        import io
        csv_text = build_csv([{'website': 'only-site'}])
        rows = list(csv_mod.reader(io.StringIO(csv_text)))
        assert rows[1][1:] == [''] * 6   # 缺失字段以空串填充


class TestExportGate:
    def test_unconfirmed_raises(self, tmp_path):
        """未显式确认（False）必须拒绝写盘——代码层门禁"""
        with pytest.raises(PermissionError, match='显式确认'):
            export_to_csv_file([], str(tmp_path / 'out.csv'), confirm_plaintext=False)

    def test_confirmed_writes_bom(self, tmp_path):
        """确认后写盘：UTF-8-sig BOM（Excel 直开不乱码）"""
        out = tmp_path / 'out.csv'
        assert export_to_csv_file(
            [{'website': 'a', 'username': 'u', 'password': 'p', 'category': '',
              'url': '', 'totp_secret': '', 'notes': ''}],
            str(out), confirm_plaintext=True)
        raw = out.read_bytes()
        assert raw.startswith(b'\xef\xbb\xbf')
        assert out.read_text(encoding='utf-8-sig').splitlines()[0].startswith('"website"')

    def test_written_file_roundtrip(self, tmp_path):
        """写出的 CSV 可被 csv 模块无损解析回原字段数"""
        import csv as csv_mod
        out = tmp_path / 'r.csv'
        export_to_csv_file(
            [{'website': '=evil', 'username': 'u', 'password': 'p', 'category': 'c',
              'url': 'https://x', 'totp_secret': 'KEY', 'notes': 'n'}],
            str(out), confirm_plaintext=True)
        rows = list(csv_mod.reader(out.open(encoding='utf-8-sig')))
        assert rows[1][0] == "'=evil"   # 注入防护前缀已写入
        assert rows[1][5] == 'KEY'
