"""安全日志查看器对话框（只读时间线，最近事件新→旧）。"""

from html import escape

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
from utils import security_log as events
from utils.i18n import t
from utils.icon_manager import IconManager
from utils.security_log import SecurityLog
from utils.styles import StyleManager, ThemeManager

# 事件 → SDS 颜色令牌键：色值由主题包定义，主题切换即时生效。
# 标签取自 utils.security_log.EVENT_LABELS（与 Web 日志页同一词表）——此前这里自维护一份
# 标签表，手动锁屏事件 lock_overlay 两边都漏了，界面上直接显示英文事件名。
_EVENT_TONES = {
    events.EVENT_LOGIN_SUCCESS: 'status.success',
    events.EVENT_LOGIN_FAILURE: 'status.danger',
    events.EVENT_LOGOUT: 'text.muted',
    events.EVENT_LOCK: 'status.warning',
    events.EVENT_MANUAL_LOCK: 'status.info',
    events.EVENT_EXPORT: 'status.info',
    events.EVENT_IMPORT: 'status.info',
    events.EVENT_CSV_PLAINTEXT: 'status.danger',
    events.EVENT_EXPORT_DENIED: 'status.warning',
    events.EVENT_REVERT: 'accent.base',
    events.EVENT_STATS_VIEWED: 'text.muted',
    events.EVENT_DELETE_ENTRY: 'status.danger',
}


class SecurityLogDialog(QDialog):
    """安全日志时间线（只读）"""

    def __init__(self, seclog: SecurityLog, parent=None):
        super().__init__(parent)
        self.seclog = seclog
        self._rows_layout = None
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

        note = QLabel(t('仅记录本次运行内的敏感操作时间线（不落盘，重启清零）。'))
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {c(theme, 'text.muted')}; font-size: 11px;")
        layout.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        self._rows_layout = QVBoxLayout(content)
        self._rows_layout.setSpacing(8)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)
        self.render_entries()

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

    def render_entries(self):
        """（重）画事件行。只动滚动区里的内容——不能重跑 setup_ui()：对话框已有布局，
        Qt 会拒绝再挂一个，「清空日志」于是清了内存却刷不了界面。"""
        theme = ThemeManager.current()
        c = design_tokens.color
        lay = self._rows_layout
        while lay.count():
            item = lay.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # 先从对象树摘掉再延迟删除：findChildren 立刻看不到旧行，
                # 不必等事件循环处理 DeferredDelete
                widget.setParent(None)
                widget.deleteLater()

        entries = self.seclog.entries()
        if not entries:
            empty = QLabel(t('本次运行暂无安全事件记录。'))
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                f"color: {c(theme, 'text.muted')}; font-size: 13px; padding: 30px;")
            lay.addWidget(empty)
        for e in entries:
            # 标签来自共享词表；未登记的事件回落显示原始事件名
            label = escape(events.EVENT_LABELS.get(e.event, e.event))
            token_key = _EVENT_TONES.get(e.event, 'text.muted')
            ts = e.ts.strftime('%H:%M:%S')
            # detail 含用户名 / 文件路径等用户数据——进富文本前必须转义
            detail = f' — {escape(e.detail)}' if e.detail else ''
            row = QLabel(
                f'<span style="color:{c(theme, token_key)};"><b>{label}</b></span>'
                f'<span style="color:{c(theme, "text.muted")};"> {ts}{detail}</span>')
            row.setWordWrap(True)
            row.setStyleSheet(
                f"background: {c(theme, 'bg.canvas')};"
                f" border: 1px solid {c(theme, 'border.strong')};"
                f" border-radius: {c(theme, 'radius.sm')}; padding: 6px;")
            lay.addWidget(row)
        lay.addStretch()

    def _clear(self):
        self.seclog.clear()
        self.render_entries()

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
