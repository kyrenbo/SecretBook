"""常驻详情面板——SDS 工作台右栏（选中即显示，替代弹窗式详情）。

- 展示：网站/用户名/密码（遮罩+显示切换）/网址/强度/超龄状态/备注
- 动作：复制用户名/密码（发 clipboard_password_copied 供防护钩子）、
  编辑（password_edit_requested）、删除（password_delete_requested）
- 空态：未选中时显示占位引导
"""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from utils import design_tokens
from utils.styles import ThemeManager

_DAYS_WARN = 90


class DetailPanelWidget(QWidget):
    """右栏常驻详情"""

    clipboard_password_copied = Signal(str)   # 密码原文 → 主窗口防护钩子
    status_message = Signal(str)
    password_edit_requested = Signal(dict)
    password_delete_requested = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(240)
        self._entry: dict | None = None
        self._show_password = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)

        self._body = QWidget()
        scroll.setWidget(self._body)
        self._layout = QVBoxLayout(self._body)
        self._layout.setContentsMargins(16, 14, 16, 14)
        self._layout.setSpacing(10)

        self._show_empty()

    # ---------- 令牌助手 ----------

    def _pack(self) -> dict:
        return design_tokens.tokens(ThemeManager.current())

    # ---------- 渲染 ----------

    def show_empty(self):
        self._entry = None
        pack = self._pack()
        self._clear()
        hint = QLabel('← 从列表选择一条密码\n\n动作（复制/编辑/删除）都在这里完成')
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{pack['text.disabled']}; font-size:12px;")
        self._layout.addWidget(hint)
        self._layout.addStretch(1)

    def show_entry(self, entry: dict):
        self._entry = dict(entry)
        self._show_password = False
        self._render()

    def _render(self):
        if self._entry is None:
            self.show_empty()
            return
        pack = self._pack()
        e = self._entry
        self._clear()

        title = QLabel(e.get('website', ''))
        title.setStyleSheet(f"font-size:16px; font-weight:700; color:{pack['text.primary']};")
        self._layout.addWidget(title)

        # 强度/到期状态行
        st = self._strength_line(e, pack)
        self._layout.addWidget(st)

        self._field('用户名', e.get('username', ''),
                    on_copy=lambda: self._copy(e.get('username', ''), '用户名'))
        secret = e.get('password', '')
        shown = secret if self._show_password else ('•' * min(len(secret), 14) or '')
        self._field('密码', shown,
                    on_copy=lambda: self._copy_secret(secret),
                    extra=('显示' if not self._show_password else '隐藏',
                           self._toggle_password))
        if e.get('url'):
            self._field('网址', e['url'])
        if e.get('totp_secret'):
            self._field('两步验证码', '（详情对话框内查看实时码）')

        notes = (e.get('notes') or '').strip()
        if notes:
            nl = QLabel(notes)
            nl.setWordWrap(True)
            nl.setStyleSheet(f"color:{pack['text.secondary']}; font-size:11.5px;")
            self._layout.addWidget(nl)

        self._layout.addStretch(1)

        btns = QHBoxLayout()
        edit = QPushButton('编辑')
        edit.clicked.connect(lambda: self.password_edit_requested.emit(dict(self._entry)))
        dele = QPushButton('删除')
        dele.setStyleSheet(
            f"background:{pack['status.danger.soft']}; color:{pack['status.danger']};"
            'border:none; border-radius:8px; padding:7px 16px; font-weight:600;')
        dele.clicked.connect(lambda: self.password_delete_requested.emit(dict(self._entry)))
        btns.addWidget(edit, stretch=1)
        btns.addWidget(dele, stretch=1)
        self._layout.addLayout(btns)

    def _strength_line(self, e: dict, pack: dict) -> QLabel:
        score = e.get('strength_score')
        try:
            score = int(score)
        except (TypeError, ValueError):
            score = None
        age = self._age(e)
        bits = []
        if score is not None:
            label = '强' if score >= 80 else ('中' if score >= 50 else '弱')
            color = (pack['status.success'] if score >= 80
                     else pack['status.warning'] if score >= 50 else pack['status.danger'])
            bits.append(f"<span style='color:{color};font-weight:600'>强度 {label} {score}</span>")
        if age >= 0:
            if age >= _DAYS_WARN:
                bits.append(f"<span style='color:{pack['status.danger']}'>超龄 {age} 天</span>")
            else:
                bits.append(f"<span style='color:{pack['status.success']}'>更新于 {age} 天前</span>")
        line = QLabel(' · '.join(bits) if bits else '')
        line.setTextFormat(Qt.RichText)
        return line

    @staticmethod
    def _age(e: dict) -> int:
        raw = str(e.get('updated_at') or '')[:10]
        try:
            return (date.today() - date.fromisoformat(raw)).days
        except ValueError:
            return -1

    def _field(self, label: str, value: str, on_copy=None, extra=None):
        pack = self._pack()
        cap = QLabel(label)
        cap.setStyleSheet(f"color:{pack['text.muted']}; font-size:10.5px;")
        self._layout.addWidget(cap)

        row = QWidget()
        row.setStyleSheet(
            f"background:{pack['input.bg']}; border:1px solid {pack['border.subtle']};"
            f'border-radius:8px;')
        r = QHBoxLayout(row)
        r.setContentsMargins(10, 7, 10, 7)
        val = QLabel(value if value else '—')
        val.setTextInteractionFlags(Qt.TextSelectableByMouse)
        val.setStyleSheet(f"color:{pack['text.primary']}; border:none; background:transparent;")
        r.addWidget(val, stretch=1)
        if extra:
            text, cb = extra
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                f'color:{pack["accent.base"]}; background:transparent; border:none;'
                'font-size:11px;')
            b.clicked.connect(cb)
            r.addWidget(b)
        if on_copy:
            b = QPushButton('复制')
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                f'color:{pack["accent.base"]}; background:transparent; border:none;'
                'font-size:11px;')
            b.clicked.connect(on_copy)
            r.addWidget(b)
        self._layout.addWidget(row)

    # ---------- 动作 ----------

    def _copy(self, text: str, what: str):
        if not text:
            return
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        self.status_message.emit(f'{what}已复制')

    def _copy_secret(self, secret: str):
        if not secret:
            return
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(secret)
        self.status_message.emit('密码已复制到剪贴板')
        self.clipboard_password_copied.emit(secret)

    def _toggle_password(self):
        self._show_password = not self._show_password
        self._render()

    def _clear(self):
        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
