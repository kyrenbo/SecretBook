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

from utils.icon_manager import IconManager
from utils.styles import StyleManager
from utils.vault_stats import get_vault_stats


def _card(label: str, value: str, color: str) -> QFrame:
    from PySide6.QtWidgets import QFrame
    frame = QFrame()
    frame.setStyleSheet(
        'QFrame { background: #f8f9fa; border: 1px solid #e0e0e0;'
        ' border-radius: 8px; }')
    col = QVBoxLayout(frame)
    col.setContentsMargins(10, 10, 10, 10)
    val = QLabel(value)
    val.setAlignment(Qt.AlignCenter)
    val.setFont(QFont('Microsoft YaHei', 18, QFont.Bold))
    val.setStyleSheet(f'color: {color}; border: none; background: transparent;')
    lab = QLabel(label)
    lab.setAlignment(Qt.AlignCenter)
    lab.setStyleSheet(
        'color: #6c757d; font-size: 12px; border: none; background: transparent;')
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
        IconManager.set_window_icon(self)
        self.setWindowTitle('密码库统计')
        self.setFixedSize(560, 380)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(28, 28, 28, 28)

        title = QLabel('📊 密码库统计')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 14, QFont.Bold))
        title.setStyleSheet('color: #2c3e50;')
        layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(12)

        score = self.stats['avg_score']
        score_text = f'{score:.1f}' if score is not None else '—'
        score_color = '#27ae60' if (score or 0) >= 3 else ('#f39c12' if (score or 0) >= 2 else '#e74c3c')

        cards = [
            ('总条数', str(self.stats['total']), '#2c3e50'),
            ('平均强度分', score_text, score_color),
            ('强密码', str(self.stats['strong_count']), '#27ae60'),
            ('弱密码', str(self.stats['weak_count']), '#e74c3c'),
            ('超龄（>90天）', str(self.stats['stale_count']), '#f39c12'),
            ('近7天更新', str(self.stats['recent_count']), '#3498db'),
        ]
        for i, (label, value, color) in enumerate(cards):
            grid.addWidget(_card(label, value, color), i // 3, i % 3)
        layout.addLayout(grid)

        hint = QLabel('口径说明：超龄与近 7 天基于 updated_at/created_at；'
                      '平均强度分为 0-4（与强度评估一致）。')
        hint.setWordWrap(True)
        hint.setStyleSheet('color: #95a5a6; font-size: 11px;')
        layout.addWidget(hint)

        layout.addStretch()
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton('关闭')
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        for child in self.findChildren(QPushButton):
            if child.text() == '关闭':
                child.setStyleSheet(StyleManager.get_secondary_button_style())
