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

from utils.icon_manager import IconManager
from utils.security_log import SecurityLog
from utils.styles import StyleManager

_EVENT_LABELS = {
    'login_success': ('登录成功', '#27ae60'),
    'login_failure': ('登录失败', '#e74c3c'),
    'logout': ('注销', '#7f8c8d'),
    'auto_lock': ('自动锁定', '#f39c12'),
    'export': ('导出加密备份', '#3498db'),
    'csv_plaintext_export': ('明文 CSV 导出', '#e74c3c'),
    'revert': ('版本回滚', '#9b59b6'),
    'stats_viewed': ('查看统计', '#95a5a6'),
}


class SecurityLogDialog(QDialog):
    """安全日志时间线（只读）"""

    def __init__(self, seclog: SecurityLog, parent=None):
        super().__init__(parent)
        self.seclog = seclog
        self.setup_ui()
        self.apply_styles()

    def setup_ui(self):
        IconManager.set_window_icon(self)
        self.setWindowTitle('安全日志')
        self.setFixedSize(520, 520)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(28, 28, 28, 28)

        title = QLabel('🛡️ 安全日志')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 14, QFont.Bold))
        title.setStyleSheet('color: #2c3e50;')
        layout.addWidget(title)

        note = QLabel('仅记录本次运行内的敏感操作时间线（不落盘，重启清零）。')
        note.setWordWrap(True)
        note.setStyleSheet('color: #95a5a6; font-size: 11px;')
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
            empty = QLabel('本次运行暂无安全事件记录。')
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet('color: #95a5a6; font-size: 13px; padding: 30px;')
            content_layout.addWidget(empty)
        for e in entries:
            label, color = _EVENT_LABELS.get(e.event, (e.event, '#7f8c8d'))
            ts = e.ts.strftime('%H:%M:%S')
            detail = f' — {e.detail}' if e.detail else ''
            row = QLabel(
                f'<span style="color:{color};"><b>{label}</b></span>'
                f'<span style="color:#95a5a6;"> {ts}{detail}</span>')
            row.setWordWrap(True)
            row.setStyleSheet(
                'background: #f8f9fa; border: 1px solid #e0e0e0;'
                'border-radius: 6px; padding: 6px;')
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
