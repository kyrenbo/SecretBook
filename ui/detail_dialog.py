"""密码条目详情对话框（只读完整展示 + 逐字段复制）"""

from PySide6.QtCore import Qt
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

from utils.icon_manager import IconManager
from utils.styles import StyleManager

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
        self.setFixedSize(480, 560)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(28, 28, 28, 28)

        title = QLabel(f'🔍 {self.entry.get("website", "")}')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 15, QFont.Bold))
        title.setStyleSheet('color: #2c3e50;')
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

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)

        # 底部：复制提示 + 关闭
        self.status_hint = QLabel('')
        self.status_hint.setStyleSheet('color: #27ae60; font-size: 12px;')
        layout.addWidget(self.status_hint)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton('关闭')
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _field_row(self, label: str, key: str, value: str) -> QFrame:
        """单字段行：标签 + 值（密码默认打码）+ 复制按钮"""
        frame = QFrame()
        frame.setStyleSheet(
            'QFrame { background: #f8f9fa; border: 1px solid #e0e0e0;'
            ' border-radius: 6px; }')
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        label_widget = QLabel(label)
        label_widget.setFixedWidth(70)
        label_widget.setStyleSheet(
            'color: #6c757d; font-size: 12px; border: none; background: transparent;')
        row.addWidget(label_widget)

        display = value
        if key == 'password' and value:
            display = '•' * min(len(value), 12)
        value_widget = QLabel(display if value else '（空）')
        value_widget.setWordWrap(key == 'notes')
        value_widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
        value_widget.setStyleSheet(
            'color: #2c3e50; font-size: 13px; border: none; background: transparent;')
        row.addWidget(value_widget, stretch=1)

        if key == 'password' and value:
            toggle = QPushButton('👁')
            toggle.setFixedWidth(32)
            toggle.setToolTip('显示/隐藏密码')
            toggle.clicked.connect(
                lambda: value_widget.setText(
                    value if value_widget.text().startswith('•') else '•' * min(len(value), 12)))
            row.addWidget(toggle)

        copy_btn = QPushButton('复制')
        copy_btn.setFixedWidth(48)
        copy_btn.setToolTip(f'复制{label}')
        copy_btn.clicked.connect(lambda: self._copy(key, value))
        row.addWidget(copy_btn)

        return frame

    def _copy(self, key: str, value: str):
        from PySide6.QtWidgets import QApplication
        if not value:
            return
        QApplication.clipboard().setText(value)
        label_map = {k: l for k, l in _FIELDS}
        self.status_hint.setText(f'已复制：{label_map.get(key, key)}')

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        for child in self.findChildren(QPushButton):
            if child.text() == '关闭':
                child.setStyleSheet(StyleManager.get_secondary_button_style())
            elif child.text() == '复制':
                child.setStyleSheet(StyleManager.get_secondary_button_style())
