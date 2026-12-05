"""密码健康报告对话框（只读展示扫描结果）"""

from datetime import datetime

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

from utils.health_report import scan_password_health
from utils.icon_manager import IconManager
from utils.styles import StyleManager

# 健康分→文案与颜色
_SCORE_META = [
    (80, '🟢 健康', '#27ae60'),
    (50, '🟡 一般', '#f39c12'),
    (0, '🔴 需要处理', '#e74c3c'),
]


def _score_meta(score: int):
    for threshold, label, color in _SCORE_META:
        if score >= threshold:
            return label, color
    return _SCORE_META[-1][1:]


class HealthReportDialog(QDialog):
    """密码健康报告：总分卡片 + 弱密码清单 + 复用清单"""

    def __init__(self, passwords: list, parent=None):
        super().__init__(parent)
        self.result = scan_password_health(passwords)
        self.setup_ui()
        self.apply_styles()

    def setup_ui(self):
        IconManager.set_window_icon(self)
        self.setWindowTitle('密码健康报告')
        self.setFixedSize(560, 640)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(26, 26, 26, 26)

        title = QLabel('🏥 密码健康报告')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 15, QFont.Bold))
        title.setStyleSheet('color: #2c3e50;')
        layout.addWidget(title)

        # 总分卡片
        score = self.result['health_score']
        label, color = _score_meta(score)
        card = QLabel(
            f'<div style="background:#f8f9fa; border:1px solid #e0e0e0; '
            f'border-radius:10px; padding:14px;">'
            f'<div style="color:{color}; font-size:26px; font-weight:bold;">{score} 分 · {label}</div>'
            f'<div style="color:#6c757d; font-size:12px; margin-top:4px;">'
            f'共 {self.result["total"]} 条记录 · '
            f'{len(self.result["weak"])} 条弱密码 · '
            f'{len(self.result["reused"])} 组复用'
            f'（扫描于 {datetime.now().strftime("%Y-%m-%d %H:%M")}）</div></div>')
        layout.addWidget(card)

        # 可滚动详情
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(10)
        content_layout.setContentsMargins(0, 0, 0, 0)

        if not self.result['weak'] and not self.result['reused'] and not self.result['stale']:
            empty = QLabel('🎉 太棒了！没有发现弱密码或复用问题。')
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet('color: #27ae60; font-size: 14px; padding: 30px;')
            content_layout.addWidget(empty)
        else:
            if self.result['stale']:
                content_layout.addWidget(self._section_header('⏳ 超龄密码（超过 90 天，建议更换）'))
                for entry, age in self.result['stale']:
                    row = QLabel(
                        f'<b>{entry.get("website", "")}</b> · {entry.get("username", "")}'
                        f'<div style="color:#7f8c8d; font-size:11px;">'
                        f'已使用 {age} 天——长期不换的密码泄露风险随时间累积</div>')
                    row.setWordWrap(True)
                    row.setStyleSheet(
                        'background:#f4f6f7; border:1px solid #bdc3c7;'
                        'border-radius:6px; padding:8px;')
                    content_layout.addWidget(row)

            if self.result['weak']:
                content_layout.addWidget(self._section_header('⚠️ 弱密码（建议更换）'))
                for entry, strength in self.result['weak']:
                    row = QLabel(
                        f'<b>{entry.get("website", "")}</b> · {entry.get("username", "")}'
                        f'<div style="color:#e74c3c; font-size:11px;">'
                        f'强度：{strength["label"]}（熵约 {strength["entropy"]} bit）'
                        f'{"；" + "；".join(strength["suggestions"][:1]) if strength["suggestions"] else ""}'
                        f'</div>')
                    row.setWordWrap(True)
                    row.setStyleSheet(
                        'background:#fdf0ef; border:1px solid #f5b7b1;'
                        'border-radius:6px; padding:8px;')
                    content_layout.addWidget(row)

            if self.result['reused']:
                content_layout.addWidget(self._section_header('🔁 复用密码（一处泄露，多处沦陷）'))
                for group in self.result['reused']:
                    tag = ('🔴 跨站复用' if group['cross_site'] else '🟠 同站复用')
                    sites = '、'.join({e.get('website', '') for e in group['entries']})
                    row = QLabel(
                        f'{tag} · {len(group["entries"])} 条共用同一密码'
                        f'<div style="color:#6c757d; font-size:11px;">涉及：{sites}</div>')
                    row.setWordWrap(True)
                    row.setStyleSheet(
                        'background:#fef9e7; border:1px solid #f7dc6f;'
                        'border-radius:6px; padding:8px;')
                    content_layout.addWidget(row)

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)

        # 关闭按钮
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton('关闭')
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _section_header(self, text: str) -> QLabel:
        header = QLabel(text)
        header.setFont(QFont('Microsoft YaHei', 12, QFont.Bold))
        header.setStyleSheet('color: #2c3e50; margin-top: 4px;')
        return header

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        for child in self.findChildren(QPushButton):
            if child.text() == '关闭':
                child.setStyleSheet(StyleManager.get_secondary_button_style())
