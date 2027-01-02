"""多语言基建（i18n 立项第一支柱）。

设计取舍（诚实边界）：
- 采用**查表翻译**（LOCALES dict）而非 Qt tr()/.ts 工具链——自研项目无翻译团队，
  查表可测试、无 lrelease 工具链依赖、切换即时生效（QTranslator 需重载 UI）
- **零 Qt 依赖**：本模块纯 Python（CI 只装 4 个包无 PySide6，模块级 import Qt
  会让测试收集期炸——PR#47 pyperclip 同款教训）；语言变化用回调列表广播
- key 缺失时回退中文源文案（zh 是源语言，en 逐步补齐）——**宁缺毋假**
"""
from __future__ import annotations

DEFAULT_LANGUAGE = 'zh'

LOCALES: dict[str, dict[str, str]] = {
    'zh': {},   # 中文 = 源语言：key 即中文文案本身，zh 表恒空（t() 直接回退 key）
    'en': {
        # 登录页（key = 中文源文案）
        '🔐 密码管理': '🔐 Password Manager',
        '用户名:': 'Username:',
        '密码:': 'Password:',
        '记住密码': 'Remember password',
        # 「登录」的译文曾是「Unlock Vault」，但那是一条从没人用过的条目（登录按钮当时没有接入翻译），
        # 结果按钮接入后差点显示成 Unlock Vault。登录页的「登录」是 Sign in。
        '登录': 'Sign in',
        '注册': 'Register',
        '密码本 - 登录': 'SecretBook - Sign in',
        # 「请输入用户名」「请输入密码」两条早已在表里（见下方统计对话框一组），不重复登记。
        '请输入用户名和密码': 'Please enter your username and password',
        '用户名或密码错误': 'Incorrect username or password',
        '登录失败': 'Sign-in failed',
        '密码长度至少6位': 'The password must be at least 6 characters',
        '注册成功': 'Registered',
        '注册失败': 'Registration failed',
        '用户注册成功，请登录': 'Account created. Please sign in.',
        '用户名已存在': 'That username is already taken',
        '警告': 'Warning',
        '用户名或主密码错误': 'Incorrect username or master password',
        # 锁屏遮罩（带 {} 的是模板，调用处再 .format）
        '🔒  已锁定': '🔒  Locked',
        '输入主密码解锁': 'Enter your master password to unlock',
        '解锁': 'Unlock',
        '当前用户：{}': 'Current user: {}',
        '主密码错误，剩余尝试次数：{}': 'Wrong master password. Attempts left: {}',
        # 菜单
        '文件': 'File',
        '工具': 'Tools',
        '设置': 'Settings',
        '健康报告': 'Health report',
        '导出明文 CSV…': 'Export plaintext CSV…',
        '导入 KeePass CSV…': 'Import KeePass CSV…',
        '密码库统计': 'Vault statistics',
        '安全日志': 'Security log',
        '空闲自动锁定': 'Idle auto-lock',
        # 工具菜单 action（含 emoji 前缀，key 与源文案逐字一致）
        '🏥 密码健康报告': '🏥 Password health report',
        '📄 导出 CSV（明文，高危）': '📄 Export CSV (plaintext, high risk)',
        '📥 从 KeePass CSV 导入…': '📥 Import from KeePass CSV…',
        '📊 密码库统计': '📊 Vault statistics',
        '🛡️ 安全日志': '🛡️ Security log',
        # 设置菜单
        '不启用': 'Disabled',
        # 详情对话框
        '详情': 'Details',
        '网站/应用': 'Website / App',
        '分类': 'Category',
        '账号': 'Username',
        '密码': 'Password',
        '网址': 'URL',
        '备注': 'Notes',
        '验证码': 'TOTP Code',
        '（空）': '(empty)',
        # 健康报告对话框
        '密码健康报告': 'Password Health Report',
        '🎉 太棒了！没有发现弱密码或复用问题。':
            '🎉 Awesome! No weak or reused passwords found.',
        '仅记录本次运行内的敏感操作时间线（不落盘，重启清零）。':
            'Timeline of sensitive operations in this session only '
            '(in memory, cleared on restart).',
        '本次运行暂无安全事件记录。': 'No security events recorded this session.',
        '🔍 检查泄露库（HIBP k-匿名）': '🔍 Check breach database (HIBP k-anonymity)',
        '检查中…': 'Checking…',
        '检查中… {}/{}': 'Checking… {}/{}',
        # CSV 导出三段式
        '⚠️ 这将导出完全明文的密码': '⚠️ This will export all passwords in plaintext',
        '请确认你了解以下风险': 'Please confirm you understand the risks',
        '最后一步：输入确认词': 'Final step: type the confirmation word',
        '我了解导出的 CSV 文件包含全部密码明文，并自行承担保管责任':
            'I understand the exported CSV contains all passwords in plaintext '
            'and I am responsible for its safekeeping',
        '继续': 'Continue',
        # 主窗口标题
        '密码本': 'PasswordBook',
        # 主窗口状态栏与 About
        '就绪': 'Ready',
        '已解锁': 'Unlocked',
        '锁屏遮罩已在设置中关闭': 'Lock overlay is disabled in settings',
        '剪贴板已清除': 'Clipboard cleared',
        '剪贴板中的密码已自动清除': 'Password auto-cleared from clipboard',
        '长时间无操作，已自动锁定': 'Auto-locked after inactivity',
        '共 {n} 条密码记录': '{n} entries',
        '显示 {n} 条记录': 'Showing {n} entries',
        '关于密码本': 'About PasswordBook',
        '一个简单安全的密码管理工具': 'A simple and secure local password manager',
        '功能特点：': 'Features:',
        '本地加密存储': 'Local encrypted storage',
        '用户账户管理': 'Multiple user accounts',
        '密码安全查看': 'Secure password viewing',
        '一键复制功能': 'One-click copy',
        '搜索过滤功能': 'Search and filtering',
        '开发：Python + PySide6': 'Built with Python + PySide6',
        # 快捷键 action / 图标轨 / 托盘
        '防肩窥模式': 'Privacy mode',
        '快速搜索': 'Quick search',
        '锁定屏幕': 'Lock screen',
        '条目': 'Entries',
        '健康': 'Health',
        '日志': 'Log',
        '密码本仍在运行': 'Still running',
        '已最小化到系统托盘，双击托盘图标即可还原':
            'Minimized to tray; double-click the tray icon to restore',
        '连续 {n} 次解锁失败，升级强制注销':
            '{n} failed unlock attempts; signed out for safety',
        # 消息框与状态栏
        '防肩窥模式中…{s}s': 'Privacy mode… {s}s',
        '剪贴板安全提醒': 'Clipboard security notice',
        '检测到剪贴板中可能残留上次复制的密码。\n\n是否立即清除剪贴板？':
            'The clipboard may still hold the password you copied.\n\nClear it now?',
        '提示': 'Notice',
        '没有密码数据可以导出': 'No password data to export',
        '导出失败': 'Export failed',
        '写文件失败': 'Failed to write the file',
        '主题已切换为「{theme}」': 'Theme switched to {theme}',
        '深色': 'Dark',
        '浅色': 'Light',
        # 统计对话框
        '总条数': 'Total entries',
        '平均强度分': 'Avg. strength',
        '强密码': 'Strong',
        '弱密码': 'Weak',
        '超龄（>90天）': 'Stale (>90d)',
        '近7天更新': 'Updated in 7d',
        '口径说明：超龄与近 7 天基于 updated_at/created_at；平均强度分为 0-4（与强度评估一致）。':
            'Scoring: stale and 7-day counts use updated_at/created_at; '
            'average strength is 0-4 (same scale as strength evaluation).',
        '关闭': 'Close',
        # 工具栏（分类名与「全部分类/未分类」哨兵来自用户数据与过滤逻辑，刻意不翻译）
        '➕ 添加': '➕ Add',
        '🔍 搜索网站、用户名或备注...': '🔍 Search sites, usernames or notes...',
        '🗑️ 重置': '🗑️ Reset',
        '🔄 刷新': '🔄 Refresh',
        # 生成器对话框
        '生成密码': 'Generate password',
        '🔐 生成强密码': '🔐 Generate a strong password',
        '长度': 'Length',
        '大写 A-Z': 'Uppercase A-Z',
        '小写 a-z': 'Lowercase a-z',
        '数字 0-9': 'Digits 0-9',
        '符号 !@#': 'Symbols !@#',
        '排除易混淆字符 (0O1lI)': 'Exclude ambiguous chars (0O1lI)',
        '本次生成历史': 'Generated this session',
        '换一个': 'Regenerate',
        '使用此密码': 'Use this password',
        '清空生成历史': 'Clear generated history',
        # 密码编辑对话框
        '添加密码': 'Add password',
        '编辑密码': 'Edit password',
        '添加新密码': 'Add a new password',
        '生成': 'Generate',
        '保存': 'Save',
        '还原上一版本': 'Restore previous version',
        '恢复本次编辑之前的密码内容': 'Restore the entry content from before this edit',
        '还原确认': 'Restore confirmation',
        '将恢复到上一版本的内容，当前输入会被丢弃。继续？':
            'The previous version will be restored and your current input discarded. Continue?',
        '还原成功': 'Restored',
        '还原失败': 'Restore failed',
        '请输入网站/应用名称': 'Enter a site / app name',
        '请输入用户名': 'Enter a username',
        '请输入密码': 'Enter a password',
        '弱密码提醒': 'Weak password warning',
        '当前密码强度': 'Current password strength',
        '仍然要保存这个密码吗？': 'Save this password anyway?',
        '输入验证': 'Input validation',
        '请至少勾选一个字符集': 'Select at least one character set',
        '两步验证密钥': 'TOTP secret',
        # CSV 明文导出三段式
        '⚠️ 高危操作：明文导出': '⚠️ High-risk operation: plaintext export',
        '← 上一步': '← Back',
        '取消': 'Cancel',
        '请输入 {w}（区分大小写）': 'Type {w} (case-sensitive)',
        '即将导出 {n} 条密码记录为 CSV 明文文件。':
            'About to export {n} password entries as a plaintext CSV file.',
        '明文 CSV 意味着：': 'A plaintext CSV means:',
        '• 任何能读取该文件的程序/人都能拿到你的<b>全部密码</b>':
            '• Anyone who can read this file gets <b>all of your passwords</b>',
        '• 文件内容不受本应用加密保护，也无法撤回':
            "• Its contents are not covered by this app's encryption and cannot be recalled",
        '• Excel 打开时需警惕公式注入（本应用已做防护转义）':
            '• Beware of formula injection when opening in Excel (this app escapes formulas)',
        '输入 {w}（区分大小写）以解锁导出：':
            'Type {w} (case-sensitive) to unlock the export:',
        '显示/隐藏': 'Show / hide',
        # 详情对话框动作与提示
        '复制': 'Copy',
        '显示': 'Show',
        '隐藏': 'Hide',
        '显示/隐藏密码': 'Show / hide password',
        '已复制：': 'Copied: ',
    },
}

# 语言变化监听（纯回调列表；UI 层注册时自行包装 Qt 逻辑）
_listeners: list = []


def on_language_changed(callback) -> None:
    """注册语言变化监听（无去重：同函数重复注册会收到多次回调）"""
    _listeners.append(callback)


def _emit_language_changed(lang: str) -> None:
    for cb in _listeners:
        cb(lang)


class LanguageManager:
    """当前语言 + 变化广播"""

    def __init__(self):
        self._current = DEFAULT_LANGUAGE

    def current(self) -> str:
        return self._current

    def set_language(self, lang: str):
        """切换语言；未知语言抛 ValueError（宁缺毋假，不静默回退）"""
        if lang not in LOCALES:
            raise ValueError(f'未知语言: {lang!r}（可用: {sorted(LOCALES)}）')
        changed = lang != self._current
        self._current = lang
        if changed:
            _emit_language_changed(lang)

    def t(self, key: str) -> str:
        """查表翻译：en 缺条目 → 回退中文源文案（key 即中文）"""
        return LOCALES.get(self._current, {}).get(key) or LOCALES[DEFAULT_LANGUAGE].get(key) or key


_manager = LanguageManager()


def t(key: str) -> str:
    """模块级便捷入口（单例语义，SecretBook 单窗口应用）"""
    return _manager.t(key)


def set_language(lang: str):
    _manager.set_language(lang)


def manager() -> LanguageManager:
    return _manager
