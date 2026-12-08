"""单列条目列表——SDS 工作台中栏。

替代旧 PasswordTableWidget（信号契约同名同义，主窗口接线零重写）：
- 每行：首字头像 + 名称/用户名 + 强度 pill（+2FA 徽章）
- 行内快捷动作：复制密码（含 clipboard_password_copied 钩子）
- 选中 → entry_selected（供常驻详情面板）
- 双击 → entry_detail_requested（详情对话框，历史习惯保留）

QListWidget + setItemWidget 自绘行；样式依赖全局 QSS + 行内 widget
自绘 token 色（R3 统一迁移）。
"""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from utils import design_tokens
from utils.styles import ThemeManager

_DAYS_WARN = 90   # 与健康报告同口径：超 90 天标记


def _strength_of(pwd: dict, pack: dict) -> tuple:
    """(score, label, css_color, css_soft)——状态色令牌映射"""
    score = pwd.get('strength_score')
    if score is None:
        return None
    try:
        score = int(score)
    except (TypeError, ValueError):
        return None
    if score >= 80:
        return score, '强', pack['status.success'], pack['status.success.soft']
    if score >= 50:
        return score, '中', pack['status.warning'], pack['status.warning.soft']
    return score, '弱', pack['status.danger'], pack['status.danger.soft']


def _age_days(pwd: dict) -> int:
    """updated_at 距今天数（缺失/坏值返回 -1）"""
    raw = pwd.get('updated_at') or ''
    try:
        d = date.fromisoformat(str(raw)[:10])
    except ValueError:
        return -1
    return (date.today() - d).days


class EntryListWidget(QListWidget):
    """条目单列列表（信号契约与旧 PasswordTableWidget 一致）"""

    password_copied = Signal(str)
    clipboard_password_copied = Signal(str)
    password_edit_requested = Signal(dict)
    entry_detail_requested = Signal(dict)
    password_delete_requested = Signal(dict)
    entry_selected = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._all: list[dict] = []
        self._filter_text = ''
        self.setSpacing(4)
        self.setWordWrap(False)
        self.currentRowChanged.connect(self._emit_selection)
        self.itemDoubleClicked.connect(self._on_double_clicked)

    # ---------- 数据 ----------

    def update_data(self, passwords: list):
        self._all = list(passwords)
        self.refilter()

    def refilter(self):
        """按当前过滤词重绘（名称/用户名/备注/分类 子串匹配）"""
        self.clear()
        needle = self._filter_text.lower()
        for pwd in self._all:
            haystack = ' '.join(str(pwd.get(k, '')) for k in
                                ('website', 'username', 'notes', 'category'))
            if needle and needle not in haystack.lower():
                continue
            self._add_row(pwd)

    def set_filter(self, text: str):
        self._filter_text = text or ''
        self.refilter()

    def current_entry(self) -> dict | None:
        item = self.currentItem()
        return item.data(Qt.UserRole) if item else None

    # ---------- 行构建 ----------

    def _add_row(self, pwd: dict):
        item = QListWidgetItem()
        item.setData(Qt.UserRole, pwd)
        item.setSizeHint(QSize(0, _EntryRow.HEIGHT))
        self.addItem(item)
        self.setItemWidget(item, _EntryRow(pwd))

    def _emit_selection(self, _row: int):
        entry = self.current_entry()
        if entry is not None:
            self.entry_selected.emit(entry)

    def _on_double_clicked(self, item: QListWidgetItem):
        entry = item.data(Qt.UserRole)
        if entry is not None:
            self.entry_detail_requested.emit(entry)

    # ---------- 动作（与旧表格同名） ----------

    def copy_password(self, password: str):
        """复制密码到剪贴板并触发防护钩子"""
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(password)
        self.password_copied.emit('密码已复制到剪贴板')
        if self.clipboard_guard_hook_enabled():
            self.clipboard_password_copied.emit(password)

    def clipboard_guard_hook_enabled(self) -> bool:
        return True


class _EntryRow(QWidget):
    """行内自绘：头像 + 名称/用户名 + 强度 pill（+超龄徽章）——色随主题令牌"""

    HEIGHT = 46

    def __init__(self, pwd: dict):
        super().__init__()
        pack = design_tokens.tokens(ThemeManager.current())
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 12, 7)
        row.setSpacing(10)

        # 首字头像（accent-soft 底 + accent 文字）
        avatar = QLabel((pwd.get('website') or '？').strip()[:1].upper() or '？')
        avatar.setFixedSize(30, 30)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet(
            f"background:{pack['accent.soft']}; color:{pack['accent.base']}; "
            f'border-radius:8px; font-weight:700; font-size:13px;')
        row.addWidget(avatar)

        # 名称 + 用户名
        col = QVBoxLayout()
        col.setSpacing(1)
        name = QLabel(pwd.get('website', ''))
        name.setStyleSheet(f"font-weight:600; font-size:12.5px; color:{pack['text.primary']};")
        user = QLabel(pwd.get('username', ''))
        user.setStyleSheet(f"color:{pack['text.muted']}; font-size:10.5px;")
        col.addWidget(name)
        col.addWidget(user)
        row.addWidget(col, stretch=1)

        # 超龄徽章（danger-soft）
        age = _age_days(pwd)
        if age >= _DAYS_WARN:
            badge = QLabel(f'超龄 {age} 天')
            badge.setStyleSheet(
                f"background:{pack['status.danger.soft']}; color:{pack['status.danger']}; "
                f'border-radius:9px; padding:1px 8px; font-size:10px;')
            row.addWidget(badge)

        # 强度 pill（状态色令牌）
        st = _strength_of(pwd, pack)
        if st is not None:
            score, label, color, soft = st
            pill = QLabel(f'{label} {score}')
            pill.setStyleSheet(
                f'background:{soft}; color:{color}; border-radius:9px; '
                f'padding:1px 9px; font-size:10px; font-weight:600;')
            row.addWidget(pill)

        self.setFixedHeight(self.HEIGHT)


ON_SIZE = None   # （已由 QSize 行高取代，占位待删）
