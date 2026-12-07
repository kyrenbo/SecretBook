"""KeePass CSV 导入测试：表头映射/方言嗅探/垃圾行/去重/编码容错"""
import pytest

from utils.keepass_import import map_headers, parse_keepass_csv

KP2_CSV = (
    '"Account","Login Name","Password","Web Site","Comments"\n'
    '"GitHub","alice","Str0ng!Pass","https://github.com","work account"\n'
    '"邮箱","bob","p@ss中文","https://mail.example.com",""\n'
)


class TestMapHeaders:
    def test_keepass2_english(self):
        m = map_headers(['Account', 'Login Name', 'Password', 'Web Site', 'Comments'])
        assert m['website'] == 0 and m['username'] == 1
        assert m['password'] == 2 and m['url'] == 3 and m['notes'] == 4

    def test_keepassxc_style(self):
        m = map_headers(['Group', 'Title', 'Username', 'Password', 'URL', 'Notes'])
        assert m['category'] == 0 and m['website'] == 1 and m['url'] == 4

    def test_chinese_headers(self):
        m = map_headers(['账户', '用户名', '密码', '网址', '备注'])
        assert m['website'] == 0 and m['password'] == 2 and m['notes'] == 4

    def test_first_match_wins_on_duplicate_field(self):
        """两个列都映射到同一字段时取先出现者"""
        m = map_headers(['Title', 'Account', 'Password'])
        assert m['website'] == 0 and 'password' in m


class TestParse:
    def test_basic_parse(self, tmp_path):
        f = tmp_path / 'kp.csv'
        f.write_text(KP2_CSV, encoding='utf-8')
        result = parse_keepass_csv(f)
        assert result['skipped'] == 0
        assert len(result['entries']) == 2
        e = result['entries'][0]
        assert e['website'] == 'GitHub'
        assert e['username'] == 'alice'
        assert e['password'] == 'Str0ng!Pass'
        assert e['url'] == 'https://github.com'
        assert e['notes'] == 'work account'
        assert e['totp_secret'] == ''   # KeePass CSV 无 TOTP 列，留空

    def test_utf8_bom_tolerated(self, tmp_path):
        f = tmp_path / 'bom.csv'
        f.write_text('\ufeff' + KP2_CSV, encoding='utf-8')
        result = parse_keepass_csv(f)
        assert len(result['entries']) == 2   # BOM 不能吃掉首列表头
        assert result['entries'][0]['website'] == 'GitHub'

    def test_semicolon_dialect(self, tmp_path):
        f = tmp_path / 'semi.csv'
        f.write_text('Account;Login Name;Password\n"a";"u";"p"\n', encoding='utf-8')
        result = parse_keepass_csv(f)
        assert result['entries'][0]['website'] == 'a'

    def test_blank_and_junk_rows_skipped(self, tmp_path):
        f = tmp_path / 'junk.csv'
        f.write_text(
            'Account,Login Name,Password\n'
            '"a","u","p"\n'
            ',,\n'
            '"   ","",\n'
            '"b","u2","p2"\n', encoding='utf-8')
        result = parse_keepass_csv(f)
        assert len(result['entries']) == 2
        # 行预过滤：所有单元格 strip 后全空的行（含 ,, 与纯空白字段）静默丢弃
        assert result['skipped'] == 0

    def test_in_file_dedupe_keeps_first(self, tmp_path):
        f = tmp_path / 'dup.csv'
        f.write_text(
            'Account,Login Name,Password\n'
            '"site","u","first"\n'
            '"site","u","second"\n', encoding='utf-8')
        result = parse_keepass_csv(f)
        assert len(result['entries']) == 1
        assert result['entries'][0]['password'] == 'first'

    def test_missing_website_falls_back(self, tmp_path):
        f = tmp_path / 'noweb.csv'
        f.write_text('Account,Login Name,Password\n"",,pw\n', encoding='utf-8')
        result = parse_keepass_csv(f)
        assert result['entries'][0]['website'] == '未命名导入'

    def test_group_path_last_segment(self, tmp_path):
        f = tmp_path / 'grp.csv'
        f.write_text(
            'Group,Title,Username,Password\n'
            '"Internet/Email","Gmail","a","p"\n'
            '"Work\\Bank","SB","b","q"\n', encoding='utf-8')
        result = parse_keepass_csv(f)
        assert result['entries'][0]['category'] == 'Email'
        assert result['entries'][1]['category'] == 'Bank'

    def test_missing_required_column_raises(self, tmp_path):
        f = tmp_path / 'bad.csv'
        f.write_text('foo,bar\n1,2\n', encoding='utf-8')
        with pytest.raises(ValueError, match='必需列'):
            parse_keepass_csv(f)

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(ValueError, match='不存在'):
            parse_keepass_csv(tmp_path / 'ghost.csv')

    def test_empty_file_raises(self, tmp_path):
        f = tmp_path / 'empty.csv'
        f.write_text('', encoding='utf-8')
        with pytest.raises(ValueError, match='为空'):
            parse_keepass_csv(f)

    def test_columns_report(self, tmp_path):
        f = tmp_path / 'rep.csv'
        f.write_text(KP2_CSV, encoding='utf-8')
        result = parse_keepass_csv(f)
        assert result['columns']['Account'] == 'website'
        assert result['columns']['Password'] == 'password'
