"""密码库统计卡片对话框（只读概览）。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from utils import design_tokens
from utils.i18n import t
from utils.icon_manager import IconManager
from utils.styles import StyleManager, ThemeManager
from utils.vault_stats import get_vault_stats


def _card(label: str, value: str, token_key: str) -> QFrame:
    """统计卡片：value 色走 SDS 令牌键（主题切换即时生效）"""
    theme = ThemeManager.current()
    c = design_tokens.color
    frame = QFrame()
    frame.setStyleSheet(
        f"QFrame {{ background: {c(theme, 'bg.canvas')};"
        f" border: 1px solid {c(theme, 'border.strong')};"
        f" border-radius: {c(theme, 'radius.md')}; }}")
    col = QVBoxLayout(frame)
    col.setContentsMargins(10, 10, 10, 10)
    val = QLabel(value)
    val.setAlignment(Qt.AlignCenter)
    val.setFont(QFont('Microsoft YaHei', 18, QFont.Bold))
    val.setStyleSheet(
        f'color: {c(theme, token_key)}; border: none; background: transparent;')
    lab = QLabel(label)
    lab.setAlignment(Qt.AlignCenter)
    lab.setStyleSheet(
        f"color: {c(theme, 'text.muted')}; font-size: 12px;"
        'border: none; background: transparent;')
    col.addWidget(val)
    col.addWidget(lab)
    return frame


class StatsDialog(QDialog):
    """密码库统计卡片：总数/平均强度/强密码/超龄/近期新增"""

    def __init__(self, passwords: list, parent=None):
        super().__init__(parent)
        self.stats = get_vault_stats(passwords)
        self.setup_ui()
        self.apply_styles()

    def setup_ui(self):
        theme = ThemeManager.current()
        c = design_tokens.color
        IconManager.set_window_icon(self)
        self.setWindowTitle(t('密码库统计'))
        self.setFixedSize(560, 380)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(28, 28, 28, 28)

        title = QLabel(t('📊 密码库统计'))
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 14, QFont.Bold))
        title.setStyleSheet(f"color: {c(theme, 'text.secondary')};")
        layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(12)

        score = self.stats['avg_score']
        # 标出量程：旁边的卡片都是条数，一个裸的「2.4」容易被读成百分制
        score_text = f'{score:.1f} / 4' if score is not None else '—'
        score_token = ('status.success' if (score or 0) >= 3
                       else ('status.warning' if (score or 0) >= 2
                             else 'status.danger'))

        cards = [
            (t('总条数'), str(self.stats['total']), 'text.secondary'),
            (t('平均强度分'), score_text, score_token),
            (t('强密码'), str(self.stats['strong_count']), 'status.success'),
            (t('弱密码'), str(self.stats['weak_count']), 'status.danger'),
            (t('超龄（>90天）'), str(self.stats['stale_count']), 'status.warning'),
            (t('近7天更新'), str(self.stats['recent_count']), 'status.info'),
        ]
        for i, (label, value, token_key) in enumerate(cards):
            grid.addWidget(_card(label, value, token_key), i // 3, i % 3)
        layout.addLayout(grid)

        hint = QLabel(t('口径说明：超龄与近 7 天基于 updated_at/created_at；'
                        '平均强度分为 0-4（与强度评估一致）。'))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {c(theme, 'text.muted')}; font-size: 11px;")
        layout.addWidget(hint)

        layout.addStretch()
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton(t('关闭'))
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        for child in self.findChildren(QPushButton):
            if child.text() == t('关闭'):
                child.setStyleSheet(StyleManager.get_secondary_button_style())
