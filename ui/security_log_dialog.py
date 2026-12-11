"""安全日志查看器对话框（只读时间线，最近事件新→旧）。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from utils import design_tokens
from utils.i18n import t
from utils.icon_manager import IconManager
from utils.security_log import SecurityLog
from utils.styles import StyleManager, ThemeManager

# 事件 → (标签, SDS 颜色令牌键)：色值由主题包定义，主题切换即时生效
_EVENT_LABELS = {
    'login_success': ('登录成功', 'status.success'),
    'login_failure': ('登录失败', 'status.danger'),
    'logout': ('注销', 'text.muted'),
    'auto_lock': ('自动锁定', 'status.warning'),
    'export': ('导出加密备份', 'status.info'),
    'csv_plaintext_export': ('明文 CSV 导出', 'status.danger'),
    'revert': ('版本回滚', 'accent.base'),
    'stats_viewed': ('查看统计', 'text.muted'),
}


class SecurityLogDialog(QDialog):
    """安全日志时间线（只读）"""

    def __init__(self, seclog: SecurityLog, parent=None):
        super().__init__(parent)
        self.seclog = seclog
        self.setup_ui()
        self.apply_styles()

    def setup_ui(self):
        theme = ThemeManager.current()
        c = design_tokens.color
        IconManager.set_window_icon(self)
        self.setWindowTitle(t('安全日志'))
        self.setFixedSize(520, 520)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(28, 28, 28, 28)

        title = QLabel(t('🛡️ 安全日志'))
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 14, QFont.Bold))
        title.setStyleSheet(f"color: {c(theme, 'text.secondary')};")
        layout.addWidget(title)

        note = QLabel('仅记录本次运行内的敏感操作时间线（不落盘，重启清零）。')
        note.setWordWrap(True)
        note.setText(t('仅记录本次运行内的敏感操作时间线（不落盘，重启清零）。'))
        note.setStyleSheet(f"color: {c(theme, 'text.muted')}; font-size: 11px;")
        layout.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(8)
        content_layout.setContentsMargins(0, 0, 0, 0)

        entries = self.seclog.entries()
        if not entries:
            empty = QLabel(t('本次运行暂无安全事件记录。'))
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                f"color: {c(theme, 'text.muted')}; font-size: 13px; padding: 30px;")
            content_layout.addWidget(empty)
        for e in entries:
            label, token_key = _EVENT_LABELS.get(e.event, (e.event, 'text.muted'))
            ts = e.ts.strftime('%H:%M:%S')
            detail = f' — {e.detail}' if e.detail else ''
            row = QLabel(
                f'<span style="color:{c(theme, token_key)};"><b>{label}</b></span>'
                f'<span style="color:{c(theme, "text.muted")};"> {ts}{detail}</span>')
            row.setWordWrap(True)
            row.setStyleSheet(
                f"background: {c(theme, 'bg.canvas')};"
                f" border: 1px solid {c(theme, 'border.strong')};"
                f" border-radius: {c(theme, 'radius.sm')}; padding: 6px;")
            content_layout.addWidget(row)

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        clear_btn = QPushButton('清空日志')
        clear_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        clear_btn.clicked.connect(self._clear)
        btn_row.addWidget(clear_btn)
        close_btn = QPushButton('关闭')
        close_btn.setStyleSheet(StyleManager.get_button_style())
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _clear(self):
        self.seclog.clear()
        self.setup_ui()

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
