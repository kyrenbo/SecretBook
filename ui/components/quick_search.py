"""Ctrl+K 快速搜索——聚焦搜索流（A 范式）作为全局入口。

无边框居中卡片：输入即筛（名称/用户名/备注/分类），↑↓ 选择，
Enter 复制密码（走剪贴板防护钩子），Ctrl+Enter 关闭并定位到列表条目。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from utils import design_tokens
from utils.styles import ThemeManager


class QuickSearchDialog(QDialog):
    """快速搜索浮层（无边框窗口）"""

    password_copied = Signal(str)          # 状态提示
    clipboard_password_copied = Signal(str)  # 防护钩子
    locate_requested = Signal(dict)        # Ctrl+Enter 定位到列表

    def __init__(self, parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.setModal(True)
        self._all: list[dict] = []

        pack = design_tokens.tokens(ThemeManager.current())
        self.setStyleSheet(
            f'background:{pack["bg.canvas"]}; border-radius:14px;')
        self.setFixedWidth(560)

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        head = QWidget()
        head.setStyleSheet(
            f'background:{pack["bg.surface"]};'
            f'border-bottom:1px solid {pack["border.subtle"]};')
        h = QHBoxLayout(head)
        h.setContentsMargins(16, 14, 16, 14)
        self.input = QLineEdit()
        self.input.setPlaceholderText('搜索密码…（Enter 复制 · Ctrl+Enter 定位 · Esc 关闭）')
        self.input.setStyleSheet(
            f'background:{pack["input.bg"]}; color:{pack["text.primary"]};'
            f'border:2px solid {pack["accent.base"]}; border-radius:10px;'
            'padding:10px 14px; font-size:15px;')
        self.input.textChanged.connect(self._refilter)
        self.input.returnPressed.connect(self._copy_current)
        h.addWidget(self.input)
        v.addWidget(head)

        self.results = QListWidget()
        self.results.setStyleSheet(
            f'background:{pack["bg.canvas"]}; color:{pack["text.primary"]};'
            'border:none; outline:none;')
        self.results.itemDoubleClicked.connect(lambda _i: self._copy_current())
        v.addWidget(self.results, stretch=1)

        foot = QLabel('')
        foot.setStyleSheet(
            f'background:{pack["bg.surface"]}; color:{pack["text.muted"]};'
            f'border-top:1px solid {pack["border.subtle"]};'
            'padding:6px 16px; font-size:10px;')
        self._foot = foot
        v.addWidget(foot)

    # ---------- 数据 ----------

    def open_with(self, passwords: list):
        """带全量数据打开并聚焦输入框"""
        self._all = list(passwords)
        self._refilter('')
        self.input.clear()
        self.resize(560, 380)
        self.input.setFocus()
        self.show()

    def _refilter(self, text: str):
        self.results.clear()
        needle = (text or '').lower()
        matches = [e for e in self._all
                   if not needle or needle in ' '.join(
                       str(e.get(k, '')) for k in
                       ('website', 'username', 'notes', 'category')).lower()]
        for e in matches[:8]:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, e)
            row = self._row(e)
            # 不设 sizeHint 时列表项按默认高度（约一行字）排：两行的行部件上半截被裁掉
            item.setSizeHint(row.sizeHint())
            self.results.addItem(item)
            self.results.setItemWidget(item, row)
        if self.results.count():
            self.results.setCurrentRow(0)
        self._foot.setText(
            f'{len(matches)} 条匹配 · ↑↓ 选择 · Enter 复制密码 · Ctrl+Enter 定位 · Esc 关闭')

    def _row(self, e: dict) -> QWidget:
        pack = design_tokens.tokens(ThemeManager.current())
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(14, 8, 14, 8)
        avatar = QLabel((e.get('website') or '？')[:1].upper())
        avatar.setFixedSize(26, 26)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet(
            f"background:{pack['accent.soft']}; color:{pack['accent.base']};"
            'border-radius:7px; font-weight:700;')
        h.addWidget(avatar)
        col = QVBoxLayout()
        col.setSpacing(0)
        name = QLabel(e.get('website', ''))
        name.setStyleSheet(f"color:{pack['text.primary']}; font-weight:600;")
        user = QLabel(e.get('username', ''))
        user.setStyleSheet(f"color:{pack['text.muted']}; font-size:10px;")
        col.addWidget(name)
        col.addWidget(user)
        h.addLayout(col, stretch=1)
        w.entry = e
        return w

    # ---------- 动作 ----------

    def _current(self) -> dict | None:
        item = self.results.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _copy_current(self):
        e = self._current()
        if not e:
            return
        from PySide6.QtWidgets import QApplication
        secret = e.get('password', '')
        QApplication.clipboard().setText(secret)
        self.password_copied.emit('密码已复制到剪贴板')
        self.clipboard_password_copied.emit(secret)
        self.close()

    def keyPressEvent(self, event):
        """Enter 复制 / Ctrl+Enter 定位 / Esc 关闭 / ↑↓ 交给列表"""
        from PySide6.QtCore import Qt as _Qt
        if event.key() == _Qt.Key_Escape:
            self.close()
            return
        if event.key() in (_Qt.Key_Return, _Qt.Key_Enter):
            if event.modifiers() & _Qt.ControlModifier:
                e = self._current()
                if e:
                    self.locate_requested.emit(dict(e))
                self.close()
                return
            self._copy_current()
            return
        if event.key() in (_Qt.Key_Down, _Qt.Key_Up):
            self.results.setFocus()
            self.results.keyPressEvent(event)
            self.input.setFocus()
            return
        super().keyPressEvent(event)
