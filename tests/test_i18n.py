"""多语言基建测试——查表翻译/回退/切换信号/未知语言（宁缺毋假原则）"""
import sys
from pathlib import Path
from typing import ClassVar

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.i18n import (
    DEFAULT_LANGUAGE,
    LOCALES,
    LanguageManager,
)


@pytest.fixture
def manager():
    return LanguageManager()   # 独立实例（不污染模块级单例）


class TestLookup:
    def test_zh_returns_key_itself(self, manager):
        """zh = 源语言：key 即中文文案，t() 直接返回 key"""
        assert manager.t('用户名:') == '用户名:'

    def test_en_lookup(self, manager):
        manager.set_language('en')
        assert manager.t('用户名:') == 'Username:'

    def test_missing_en_entry_falls_back_to_zh(self, manager):
        """en 表缺条目 → 回退中文源文案（宁缺毋假，不造假翻译）"""
        manager.set_language('en')
        assert manager.t('菜单里没有的文案') == '菜单里没有的文案'


class TestSwitching:
    def test_set_unknown_language_raises(self, manager):
        with pytest.raises(ValueError, match='未知语言'):
            manager.set_language('fr')

    def test_callback_emitted_only_on_change(self, manager):
        import utils.i18n as i18n_mod
        fired = []
        i18n_mod.on_language_changed(fired.append)
        try:
            manager.set_language('en')
            manager.set_language('en')   # 同语言不重复广播
            assert fired == ['en']
        finally:
            i18n_mod._listeners.remove(fired.append)

    def test_default_is_zh(self):
        assert DEFAULT_LANGUAGE == 'zh'
        assert LanguageManager().current() == 'zh'


class TestLocaleIntegrity:
    def test_zh_table_always_empty(self):
        """zh = 源语言恒空表（t() 回退 key）——被误填条目即破坏设计"""
        assert LOCALES['zh'] == {}

    def test_en_entries_values_are_ascii_or_symbol_free_of_zh(self):
        """en 表的值不得含中文（防把中文条目错填进 en 表）"""
        import re
        zh_chars = re.compile(r'[\u4e00-\u9fff]')
        bad = [k for k, v in LOCALES['en'].items() if zh_chars.search(v)]
        assert not bad, f'en 表混入中文值: {bad}'


class TestQtFreeBoundary:
    """utils 纯逻辑模块必须零 Qt 依赖（CI 只装 4 包无 PySide6）"""

    def test_utils_i18n_module_imports_without_pyside6(self):
        """屏蔽 PySide6 后 utils.i18n 仍可 import（零 Qt 依赖）"""
        import sys

        class _Blocker:
            def find_module(self, name, path=None):
                if name == 'PySide6' or name.startswith('PySide6.'):
                    return self

            def load_module(self, name):
                raise ImportError('blocked: ' + name)

        blocker = _Blocker()
        sys.meta_path.insert(0, blocker)
        try:
            sys.modules.pop('utils.i18n', None)
            sys.modules.pop('utils', None)
            import utils.i18n  # noqa: F401
        finally:
            sys.meta_path.remove(blocker)
            sys.modules.pop('utils.i18n', None)
            sys.modules.pop('utils', None)


class TestMenuCoverage:
    """菜单埋点守口：MenuManager 的菜单文案 key 必须在 en 表登记"""

    MENU_KEYS: ClassVar[list[str]] = [
        '工具', '🏥 密码健康报告', '📄 导出 CSV（明文，高危）',
        '📥 从 KeePass CSV 导入…', '📊 密码库统计', '🛡️ 安全日志',
        '设置', '空闲自动锁定', '不启用',
    ]

    def test_all_menu_keys_registered_in_en(self):
        missing = [k for k in self.MENU_KEYS if k not in LOCALES['en']]
        assert not missing, f'en 表缺菜单 key: {missing}'

    def test_menu_keys_source_matches(self):
        """en 表 key 必须与 MenuManager 源码里的菜单文案逐字一致（防改文案漏改表）"""
        src = (Path(__file__).resolve().parent.parent
               / 'ui/components/menu_manager.py').read_text(encoding='utf-8')
        for key in self.MENU_KEYS:
            assert key in src, f'MenuManager 源码已不含菜单文案: {key}（文案改了要同步 en 表）'


class TestRound3Coverage:
    """第三轮埋点守口：详情对话框与 CSV 导出域 key 全登记"""

    DETAIL_KEYS: ClassVar[list[str]] = ['详情', '网站/应用', '分类', '账号', '密码', '网址', '备注',
                   '验证码', '（空）']
    CSV_KEYS: ClassVar[list[str]] = ['⚠️ 这将导出完全明文的密码', '请确认你了解以下风险',
                '最后一步：输入确认词', '我了解导出的 CSV 文件包含全部密码明文，并自行承担保管责任',
                '继续', '⚠️ 高危操作：明文导出', '← 上一步', '取消',
                '请输入 {w}（区分大小写）', '输入 {w}（区分大小写）以解锁导出：',
                '即将导出 {n} 条密码记录为 CSV 明文文件。', '明文 CSV 意味着：',
                '• 任何能读取该文件的程序/人都能拿到你的<b>全部密码</b>',
                '• 文件内容不受本应用加密保护，也无法撤回',
                '• Excel 打开时需警惕公式注入（本应用已做防护转义）']

    def test_detail_keys_registered(self):
        missing = [k for k in self.DETAIL_KEYS if k not in LOCALES['en']]
        assert not missing, f'en 表缺详情域 key: {missing}'

    def test_csv_keys_registered(self):
        missing = [k for k in self.CSV_KEYS if k not in LOCALES['en']]
        assert not missing, f'en 表缺 CSV 域 key: {missing}'

    def test_dialog_sources_match(self):
        """详情/CSV 对话框源码里的文案 key 必须与 en 表一致（防改文案漏改表）"""
        ui_dir = Path(__file__).resolve().parent.parent / 'ui'
        for fname, keys in (('detail_dialog.py', self.DETAIL_KEYS),
                            ('csv_warning_dialog.py', self.CSV_KEYS)):
            src = (ui_dir / fname).read_text(encoding='utf-8')
            for key in keys:
                # 源码里可能被拆成多行字符串拼接——用首段（前 12 字符）锚定
                assert key[:12] in src, f'{fname} 源码已不含文案: {key}（改了要同步 en 表）'


class TestRound4Coverage:
    """第四轮埋点守口：统计对话框 / 工具栏 / 详情对话框动作域 key 全登记"""

    STATS_KEYS: ClassVar[list[str]] = ['总条数', '平均强度分', '强密码', '弱密码',
                     '超龄（>90天）', '近7天更新',
                     '口径说明：超龄与近 7 天基于 updated_at/created_at；平均强度分为 0-4（与强度评估一致）。',
                     '关闭']
    TOOLBAR_KEYS: ClassVar[list[str]] = ['➕ 添加', '🔍 搜索网站、用户名或备注...', '🗑️ 重置', '🔄 刷新']
    DETAIL_ACTION_KEYS: ClassVar[list[str]] = ['复制', '显示', '隐藏', '显示/隐藏密码', '已复制：']

    def test_new_domains_registered_in_en(self):
        missing = [k for k in (*self.STATS_KEYS, *self.TOOLBAR_KEYS, *self.DETAIL_ACTION_KEYS)
                   if k not in LOCALES['en']]
        assert not missing, f'en 表缺第四轮 key: {missing}'

    def test_new_domain_sources_match(self):
        """三个文件源码里的文案 key 必须与 en 表一致（防改文案漏改表）"""
        ui_dir = Path(__file__).resolve().parent.parent / 'ui'
        for rel, keys in (('stats_dialog.py', self.STATS_KEYS),
                          ('components/toolbar.py', self.TOOLBAR_KEYS),
                          ('detail_dialog.py', self.DETAIL_ACTION_KEYS)):
            src = (ui_dir / rel).read_text(encoding='utf-8')
            for key in keys:
                assert key[:12] in src, f'{rel} 源码已不含文案: {key}（改了要同步 en 表）'


class TestRound5Coverage:
    """第五轮埋点守口：密码编辑与生成器对话框域 key 全登记"""

    GENERATOR_KEYS: ClassVar[list[str]] = ['生成密码', '🔐 生成强密码', '长度', '大写 A-Z', '小写 a-z',
                     '数字 0-9', '符号 !@#', '排除易混淆字符 (0O1lI)', '本次生成历史',
                     '换一个', '使用此密码', '清空生成历史', '提示', '请至少勾选一个字符集']
    FORM_KEYS: ClassVar[list[str]] = ['添加密码', '编辑密码', '添加新密码', '生成', '保存',
                    '还原上一版本', '恢复本次编辑之前的密码内容', '两步验证密钥']
    MESSAGE_KEYS: ClassVar[list[str]] = ['还原确认', '将恢复到上一版本的内容，当前输入会被丢弃。继续？',
                   '还原成功', '还原失败', '请输入网站/应用名称', '请输入用户名', '请输入密码',
                   '弱密码提醒', '当前密码强度', '仍然要保存这个密码吗？', '输入验证']

    def test_round5_keys_registered_in_en(self):
        missing = [k for k in (*self.GENERATOR_KEYS, *self.FORM_KEYS, *self.MESSAGE_KEYS)
                   if k not in LOCALES['en']]
        assert not missing, f'en 表缺第五轮 key: {missing}'

    def test_round5_sources_match(self):
        ui_dir = Path(__file__).resolve().parent.parent / 'ui'
        src = (ui_dir / 'password_dialog.py').read_text(encoding='utf-8')
        for key in (*self.GENERATOR_KEYS, *self.FORM_KEYS, *self.MESSAGE_KEYS):
            assert key[:12] in src, f'password_dialog.py 源码已不含文案: {key}（改了要同步 en 表）'


class TestRound7Coverage:
    """第七轮埋点守口：主窗口状态栏与 About 域 key 全登记"""

    ROUND7_KEYS: ClassVar[list[str]] = [
        '就绪', '已解锁', '锁屏遮罩已在设置中关闭', '剪贴板已清除',
        '剪贴板中的密码已自动清除', '长时间无操作，已自动锁定',
        '共 {n} 条密码记录', '显示 {n} 条记录',
        '关于密码本', '密码本', '一个简单安全的密码管理工具', '功能特点：',
        '本地加密存储', '用户账户管理', '密码安全查看', '一键复制功能',
        '搜索过滤功能', '开发：Python + PySide6',
    ]

    def test_round7_keys_registered_in_en(self):
        missing = [k for k in self.ROUND7_KEYS if k not in LOCALES['en']]
        assert not missing, f'en 表缺第七轮 key: {missing}'

    def test_main_window_sources_match(self):
        src = (Path(__file__).resolve().parent.parent / 'ui/main_window.py').read_text(encoding='utf-8')
        for key in self.ROUND7_KEYS:
            assert key[:12] in src, f'main_window.py 源码已不含文案: {key}（改了要同步 en 表）'


class TestSettingsPersistence:
    """语言切换的 QSettings 持久化（登录页下拉与设置菜单共用 key）"""

    SETTINGS_KEY = 'language'

    def test_persist_and_restore(self):
        # QSettings 属 PySide6——CI 只装 4 包，无则跳过（本地真验证）
        QSettings = pytest.importorskip('PySide6.QtCore',
                                        reason='QSettings 需要 PySide6').QSettings
        QSettings('SecretBook', 'AppSettings').setValue(self.SETTINGS_KEY, 'en')
        assert str(QSettings('SecretBook', 'AppSettings')
                   .value(self.SETTINGS_KEY, 'zh')) == 'en'
        QSettings('SecretBook', 'AppSettings').setValue(self.SETTINGS_KEY, 'zh')

    def test_menu_and_login_share_key(self):
        """登录页下拉与设置菜单子菜单共用同一 QSettings key（一致性契约）"""
        import re
        shared = []
        for rel in ('ui/login_dialog.py', 'ui/components/menu_manager.py'):
            src = (Path(__file__).resolve().parent.parent / rel).read_text(
                encoding='utf-8')
            assert "QSettings('SecretBook', 'AppSettings')" in src
            found = re.findall(r"value\('language'[^)]*\)", src)
            shared.extend(found)
        assert shared, '两处均应读写 language 设置'

    def test_i18n_module_has_qt_free_callback_api(self):
        """UI 层桥接入口存在（on_language_changed 供菜单/登录页转接信号语义）"""
        import utils.i18n as i18n_mod
        assert hasattr(i18n_mod, 'on_language_changed')


class TestTitleCoverage:
    """标题埋点守口：主窗口/登录窗口标题 key 登记与源码一致"""

    TITLE_KEYS: ClassVar[list[str]] = ['密码本']

    def test_title_keys_registered(self):
        missing = [k for k in self.TITLE_KEYS if k not in LOCALES['en']]
        assert not missing, f'en 表缺标题 key: {missing}'

    def test_title_sources_match(self):
        for rel in ('ui/main_window.py', 'ui/login_dialog.py'):
            src = (Path(__file__).resolve().parent.parent / rel).read_text(
                encoding='utf-8')
            for key in self.TITLE_KEYS:
                assert key in src, f'{rel} 源码已不含标题文案: {key}'
