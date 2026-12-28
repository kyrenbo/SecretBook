"""密码条目详情对话框（只读完整展示 + 逐字段复制）"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from utils import design_tokens
from utils.i18n import t as _t
from utils.icon_manager import IconManager
from utils.styles import StyleManager, ThemeManager
from utils.totp import generate_totp, seconds_remaining

# 展示字段（顺序即显示顺序）：key -> 中文标签
_FIELDS = [
    ('website', '网站/应用'),
    ('category', '分类'),
    ('username', '账号'),
    ('password', '密码'),
    ('url', '网址'),
    ('notes', '备注'),
]


class EntryDetailDialog(QDialog):
    """双击条目弹出的只读详情：全字段一览 + 单字段复制按钮"""

    def __init__(self, entry: dict, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.setup_ui()
        self.apply_styles()

    def setup_ui(self):
        IconManager.set_window_icon(self)
        self.setWindowTitle(f'详情 - {self.entry.get("website", "")}')
        self.setMinimumSize(440, 320)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(28, 28, 28, 28)

        title = QLabel(f'🔍 {self.entry.get("website", "")}')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 15, QFont.Bold))
        title.setStyleSheet(
            f"color: {design_tokens.color(ThemeManager.current(), 'text.secondary')};")
        layout.addWidget(title)

        # 字段区（滚动容器，备注长也不挤）
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(8)
        content_layout.setContentsMargins(0, 0, 0, 0)

        for key, label in _FIELDS:
            value = str(self.entry.get(key, '') or '')
            content_layout.addWidget(self._field_row(label, key, value))

        # TOTP 实时验证码区（条目含 totp_secret 时显示）
        totp_secret = str(self.entry.get('totp_secret', '') or '').strip()
        if totp_secret:
            content_layout.addWidget(self._totp_row(totp_secret))

        content_layout.addStretch()
        scroll.setWidget(content)
        self._scroll = scroll
        self._content = content
        self._fitted = False
        layout.addWidget(scroll, stretch=1)

        # 底部：复制提示 + 关闭
        self.status_hint = QLabel('')
        self.status_hint.setStyleSheet(
            f"color: {design_tokens.color(ThemeManager.current(), 'status.success')};"
            'font-size: 12px;')
        layout.addWidget(self.status_hint)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton(_t('关闭'))
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _totp_row(self, secret: str) -> QFrame:
        """TOTP 验证码行：实时刷新 + 倒计时进度 + 复制按钮"""
        theme = ThemeManager.current()
        info = design_tokens.color(theme, 'status.info')
        info_deep = design_tokens.color(theme, 'status.info.pressed')
        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame {{ background: {design_tokens.color(theme, 'status.info.soft')};"
            f" border: 1px solid {design_tokens.color(theme, 'border.subtle')};"
            f" border-radius: {design_tokens.color(theme, 'radius.sm')}; }}")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        label_widget = QLabel(_t('验证码'))
        label_widget.setFixedWidth(70)
        label_widget.setStyleSheet(
            f'color: {info}; font-size: 12px; border: none; background: transparent;')
        row.addWidget(label_widget)

        self._totp_value = QLabel('------')
        self._totp_value.setFont(QFont('Consolas', 13, QFont.Bold))
        self._totp_value.setStyleSheet(
            f'color: {info_deep}; letter-spacing: 2px; border: none; background: transparent;')
        row.addWidget(self._totp_value, stretch=1)

        self._totp_bar = QLabel('')
        self._totp_bar.setFixedWidth(70)
        row.addWidget(self._totp_bar)

        copy_btn = QPushButton(_t('复制'))
        copy_btn.clicked.connect(lambda: self._copy('totp_code', self._totp_value.text()))
        row.addWidget(copy_btn)

        def refresh():
            theme = ThemeManager.current()
            remaining = seconds_remaining()
            code = generate_totp(secret)
            self._totp_value.setText(f'{code[:3]} {code[3:]}')
            width = int(remaining / 30 * 70)
            c = design_tokens.color
            color = (c(theme, 'status.success') if remaining > 10
                     else (c(theme, 'status.warning') if remaining > 5
                           else c(theme, 'status.danger')))
            self._totp_bar.setText(
                f'<div style="background:{c(theme, "status.info.soft")};'
                f' border-radius:2px; height:5px; width:70px;">'
                f'<div style="background:{color}; border-radius:2px;'
                f' height:5px; width:{width}px;">'
                f'</div></div>')

        refresh()
        self._totp_timer = QTimer(self)
        self._totp_timer.timeout.connect(refresh)
        self._totp_timer.start(1000)
        return frame

    def _field_row(self, label: str, key: str, value: str) -> QFrame:
        """单字段行：标签 + 值（密码默认打码）+ 复制按钮"""
        theme = ThemeManager.current()
        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame {{ background: {design_tokens.color(theme, 'bg.canvas')};"
            f" border: 1px solid {design_tokens.color(theme, 'border.strong')};"
            f" border-radius: {design_tokens.color(theme, 'radius.sm')}; }}")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        label_widget = QLabel(_t(label))
        label_widget.setFixedWidth(70)
        label_widget.setStyleSheet(
            f'color: {design_tokens.color(theme, "text.muted")};'
            'font-size: 12px; border: none; background: transparent;')
        row.addWidget(label_widget)

        display = value
        if key == 'password' and value:
            display = '•' * min(len(value), 12)
        value_widget = QLabel(display if value else '（空）')
        value_widget.setWordWrap(key == 'notes')
        value_widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
        value_widget.setStyleSheet(
            f'color: {design_tokens.color(theme, "text.secondary")};'
            'font-size: 13px; border: none; background: transparent;')
        row.addWidget(value_widget, stretch=1)

        if key == 'password' and value:
            masked = '•' * min(len(value), 12)

            def flip():
                revealing = value_widget.text() == masked
                value_widget.setText(value if revealing else masked)
                toggle.setText(_t('隐藏') if revealing else _t('显示'))

            toggle = QPushButton(_t('显示'))
            toggle.setToolTip(_t('显示/隐藏密码'))
            toggle.clicked.connect(flip)
            row.addWidget(toggle)

        copy_btn = QPushButton(_t('复制'))
        copy_btn.setToolTip(f'{_t("复制")}{_t(label)}')
        copy_btn.clicked.connect(lambda: self._copy(key, value))
        row.addWidget(copy_btn)

        return frame

    def showEvent(self, event):
        super().showEvent(event)
        if self._fitted:
            return
        self._fitted = True
        # 高度跟随内容：此前写死 480×560，字段多时验证码一行被挤到滚动区外看不见。
        # 内容再多也只到屏幕可用高度，其余交给滚动区
        chrome = self.sizeHint().height() - self._scroll.sizeHint().height()
        content_h = self._content.sizeHint().height() + 4
        room = max(160, self.screen().availableGeometry().height() - 80 - chrome)
        self.resize(500, chrome + min(content_h, room))

    def _copy(self, key: str, value: str):
        from PySide6.QtWidgets import QApplication
        if not value:
            return
        QApplication.clipboard().setText(value)
        label_map = dict(_FIELDS)
        self.status_hint.setText(f'{_t("已复制：")}{_t(label_map.get(key, key))}')

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        # 次级按钮自带左右内边距：宽度交给内容，写死 48px 会把「复制」两个字挤成空白
        for child in self.findChildren(QPushButton):
            if child.text() in ('关闭', '复制', '显示', '隐藏'):
                child.setStyleSheet(StyleManager.get_secondary_button_style())
