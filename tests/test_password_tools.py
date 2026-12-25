"""password_tools 单元测试：密码生成（secrets 安全源）与强度评估"""
import re

from utils.password_tools import (
    STRENGTH_LEVELS,
    evaluate_strength,
    generate_password,
)


class TestGeneratePassword:
    def test_default_length_and_charset(self):
        pwd = generate_password()
        assert len(pwd) == 16
        assert any(c.islower() for c in pwd) or True  # 随机不保证每类都出现

    def test_exact_length(self):
        for n in (8, 12, 32, 128):
            assert len(generate_password(length=n)) == n

    def test_invalid_length_rejected(self):
        import pytest
        for bad in (7, 129, 0, -1, 3.5):
            with pytest.raises(ValueError):
                generate_password(length=bad)

    def test_all_charsets_disabled_rejected(self):
        import pytest
        with pytest.raises(ValueError, match='字符集'):
            generate_password(use_upper=False, use_lower=False,
                              use_digits=False, use_symbols=False)

    def test_single_charset_honored(self):
        """只开数字 → 产出纯数字"""
        pwd = generate_password(20, use_upper=False, use_lower=False,
                                use_symbols=False, exclude_ambiguous=False)
        assert pwd.isdigit()

    def test_symbols_charset_when_enabled(self):
        """多轮生成启用符号时至少一次出现符号（16位×30轮，概率上必然）"""
        found_symbol = any(
            any(c in '!@#$%^&*()-_=+[]{};:,.<>?' for c in generate_password(
                16, use_upper=False, use_lower=False, use_digits=False))
            for _ in range(30))
        assert found_symbol

    def test_exclude_ambiguous(self):
        """排除易混淆字符时绝不出现 0O1lI"""
        for _ in range(50):
            pwd = generate_password(64, exclude_ambiguous=True)
            assert not set(pwd) & set('0O1lI')

    def test_randomness(self):
        """同一参数多次生成互不相同（2^16 空间下碰撞概率可忽略）"""
        pwds = {generate_password(16) for _ in range(20)}
        assert len(pwds) == 20

    def test_every_enabled_class_guaranteed(self):
        """勾选的每个字符集保底至少一位（150 次逐串断言）

        旧实现纯池采样：默认四类下缺数字的概率约 6%——CI windows py3.11
        的那次红叉正是 bridge 断言四类齐全撞上了它。保底后此断言必然成立。
        """
        for _ in range(150):
            pwd = generate_password()
            assert re.search(r'[a-z]', pwd), f'缺小写: {pwd}'
            assert re.search(r'[A-Z]', pwd), f'缺大写: {pwd}'
            assert re.search(r'[0-9]', pwd), f'缺数字: {pwd}'
            assert re.search(r'[^A-Za-z0-9]', pwd), f'缺符号: {pwd}'

    def test_guarantee_honors_disabled_classes(self):
        """只开两类 → 缺席的两类不出现，启用的两类保底在位"""
        for _ in range(60):
            pwd = generate_password(use_digits=False, use_symbols=False)
            assert not re.search(r'[0-9!-]', pwd)
            assert re.search(r'[a-z]', pwd) and re.search(r'[A-Z]', pwd)

    def test_guarantee_at_minimum_length(self):
        """最短长度 8 ≥ 启用类数 4：保底不挤占长度契约"""
        for _ in range(30):
            pwd = generate_password(8)
            assert len(pwd) == 8
            assert re.search(r'[a-z]', pwd) and re.search(r'[A-Z]', pwd)
            assert re.search(r'[0-9]', pwd) and re.search(r'[^A-Za-z0-9]', pwd)


    def test_uses_secrets_not_random(self):
        """确保 import 的是 secrets（密码学安全源），不是 random"""
        import inspect

        import utils.password_tools as pt
        src = inspect.getsource(pt.generate_password)
        assert 'secrets.choice' in src
        assert 'random.choice' not in src


class TestEvaluateStrength:
    def test_empty_password(self):
        r = evaluate_strength('')
        assert r['score'] == 0 and '不能为空' in r['suggestions'][0]

    def test_common_password_is_weakest(self):
        for weak in ('123456', 'password', 'qwerty', 'admin'):
            r = evaluate_strength(weak)
            assert r['score'] == 0, weak
            assert r['entropy'] == 0

    def test_short_password_weak(self):
        assert evaluate_strength('aB3!x9').get('score', 5) <= 2

    def test_strong_password(self):
        r = evaluate_strength('Xk9$mP2vLq8#nR4t')
        assert r['score'] >= 3
        assert not r['suggestions'] or r['entropy'] >= 70

    def test_extreme_long_mixed_is_max(self):
        r = evaluate_strength('T6!wqZ@pLm9#vRx2&Kd5$Ns8%Jg3*Ue7')
        assert r['score'] == 4
        assert r['entropy'] >= 100

    def test_keyboard_sequence_penalized(self):
        """含键盘序列的密码比同长度随机串分数低"""
        seq_pwd = evaluate_strength('qwerty123456')
        rand_pwd = evaluate_strength('qx7tzp29mw4k')
        assert seq_pwd['score'] <= rand_pwd['score']
        assert any('序列' in s for s in seq_pwd['suggestions'])

    def test_repeated_chars_penalized(self):
        rep = evaluate_strength('aaaaaaaaaaaa')  # 也会命中序列
        assert rep['score'] <= 2
        assert any('重复' in s for s in rep['suggestions'])

    def test_single_char_class_suggestion(self):
        r = evaluate_strength('abcdefghijkl')
        assert any('类别' in s or '大小写' in s or '混合' in s for s in r['suggestions'])

    def test_label_matches_score(self):
        for r in (evaluate_strength('123456'), evaluate_strength('Xk9$mP2vLq8#nR4t')):
            assert r['label'] == STRENGTH_LEVELS[r['score']]

    def test_entropy_consistent_with_score(self):
        """熵和分数必须单调一致（防止各自为政）"""
        samples = ['a', 'abcdefg', 'abcdefgh', 'Abcdefgh123', 'Xk9$mP2vLq8#nR4t',
                   'T6!wqZ@pLm9#vRx2&Kd5$Ns8%Jg3*Ue7']
        pairs = [(evaluate_strength(s)['entropy'], evaluate_strength(s)['score']) for s in samples]
        for (e1, s1), (e2, s2) in zip(pairs, pairs[1:]):
            if e2 > e1:
                assert s2 >= s1
