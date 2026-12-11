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

from utils import design_tokens
from utils.health_report import scan_password_health
from utils.i18n import t
from utils.icon_manager import IconManager
from utils.styles import StyleManager, ThemeManager

# 健康分→文案与 SDS 颜色令牌键（色值由主题包定义）
_SCORE_META = [
    (80, '🟢 健康', 'status.success'),
    (50, '🟡 一般', 'status.warning'),
    (0, '🔴 需要处理', 'status.danger'),
]


def _score_meta(score: int):
    for threshold, label, token_key in _SCORE_META:
        if score >= threshold:
            return label, token_key
    return _SCORE_META[-1][1:]


class HealthReportDialog(QDialog):
    """密码健康报告：总分卡片 + 弱密码清单 + 复用清单"""

    def __init__(self, passwords: list, parent=None):
        super().__init__(parent)
        self.passwords = passwords
        self.result = scan_password_health(passwords)
        self.setup_ui()
        self.apply_styles()

    def setup_ui(self):
        theme = ThemeManager.current()
        c = design_tokens.color
        muted = c(theme, 'text.muted')
        surface = c(theme, 'bg.canvas')
        border = c(theme, 'border.strong')
        IconManager.set_window_icon(self)
        self.setWindowTitle(t('密码健康报告'))
        self.setFixedSize(560, 640)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(26, 26, 26, 26)

        title = QLabel(t('🏥 密码健康报告'))
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 15, QFont.Bold))
        title.setStyleSheet(f"color: {c(theme, 'text.secondary')};")
        layout.addWidget(title)

        # 总分卡片
        score = self.result['health_score']
        label, token_key = _score_meta(score)
        card = QLabel(
            f'<div style="background:{surface}; border:1px solid {border}; '
            f'border-radius:10px; padding:14px;">'
            f'<div style="color:{c(theme, token_key)}; font-size:26px; font-weight:bold;">'
            f'{score} 分 · {label}</div>'
            f'<div style="color:{muted}; font-size:12px; margin-top:4px;">'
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
        self._content_layout = content_layout = QVBoxLayout(content)
        content_layout.setSpacing(10)
        content_layout.setContentsMargins(0, 0, 0, 0)

        # HIBP 泄露检查（懒加载：点击后联网查询，k-匿名只发 5 字符前缀）
        self._hibp_row = None
        pwned_btn = QPushButton(t('🔍 检查泄露库（HIBP k-匿名）'))
        pwned_btn.clicked.connect(lambda: self._run_hibp_check(pwned_btn))
        content_layout.addWidget(pwned_btn)

        if not self.result['weak'] and not self.result['reused'] and not self.result['stale']:
            empty = QLabel(t('🎉 太棒了！没有发现弱密码或复用问题。'))
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                f"color: {c(theme, 'status.success')}; font-size: 14px; padding: 30px;")
            content_layout.addWidget(empty)
        else:
            if self.result['stale']:
                content_layout.addWidget(self._section_header('⏳ 超龄密码（超过 90 天，建议更换）'))
                for entry, age in self.result['stale']:
                    row = QLabel(
                        f'<b>{entry.get("website", "")}</b> · {entry.get("username", "")}'
                        f'<div style="color:{muted}; font-size:11px;">'
                        f'已使用 {age} 天——长期不换的密码泄露风险随时间累积</div>')
                    row.setWordWrap(True)
                    row.setStyleSheet(
                        f'background:{c(theme, "status.info.soft")};'
                        f' border:1px solid {c(theme, "border.subtle")};'
                        f' border-radius:6px; padding:8px;')
                    content_layout.addWidget(row)

            if self.result['weak']:
                content_layout.addWidget(self._section_header('⚠️ 弱密码（建议更换）'))
                for entry, strength in self.result['weak']:
                    row = QLabel(
                        f'<b>{entry.get("website", "")}</b> · {entry.get("username", "")}'
                        f'<div style="color:{c(theme, "status.danger")}; font-size:11px;">'
                        f'强度：{strength["label"]}（熵约 {strength["entropy"]} bit）'
                        f'{"；" + "；".join(strength["suggestions"][:1]) if strength["suggestions"] else ""}'
                        f'</div>')
                    row.setWordWrap(True)
                    row.setStyleSheet(
                        f'background:{c(theme, "status.danger.soft")};'
                        f' border:1px solid {c(theme, "status.danger")};'
                        f' border-radius:6px; padding:8px;')
                    content_layout.addWidget(row)

            if self.result['reused']:
                content_layout.addWidget(self._section_header('🔁 复用密码（一处泄露，多处沦陷）'))
                for group in self.result['reused']:
                    tag = ('🔴 跨站复用' if group['cross_site'] else '🟠 同站复用')
                    sites = '、'.join({e.get('website', '') for e in group['entries']})
                    row = QLabel(
                        f'{tag} · {len(group["entries"])} 条共用同一密码'
                        f'<div style="color:{muted}; font-size:11px;">涉及：{sites}</div>')
                    row.setWordWrap(True)
                    row.setStyleSheet(
                        f'background:{c(theme, "status.warning.soft")};'
                        f' border:1px solid {c(theme, "status.warning")};'
                        f' border-radius:6px; padding:8px;')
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

    def _run_hibp_check(self, btn: QPushButton):
        """批量泄露检查：完成后用结果行替换按钮（网络错误原位降级提示）"""
        from utils.hibp import check_passwords_bulk
        btn.setEnabled(False)
        btn.setText(t('检查中…'))
        try:
            r = check_passwords_bulk(self.passwords)
        except Exception as e:   # 网络不可得原位提示，不中断报告
            btn.setText(f'检查失败：{e}')
            return
        if r.get('error'):
            btn.setText(f'检查失败：{r["error"]}')
            btn.setEnabled(True)
            return
        pwned = r['pwned']
        self._hibp_row = QLabel(
            f'<b>泄露检查完成：</b>检查 {r["checked"]} 条，'
            f'发现 {len(pwned)} 条已知泄露' + ('（次数为全球出现次数）' if pwned else ''))
        self._hibp_row.setWordWrap(True)
        idx = self._content_layout.indexOf(btn)
        self._content_layout.insertWidget(idx, self._hibp_row)
        btn.deleteLater()

    def _section_header(self, text: str) -> QLabel:
        header = QLabel(text)
        header.setFont(QFont('Microsoft YaHei', 12, QFont.Bold))
        header.setStyleSheet(
            f"color: {design_tokens.color(ThemeManager.current(), 'text.secondary')};"
            'margin-top: 4px;')
        return header

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        for child in self.findChildren(QPushButton):
            if child.text() == '关闭':
                child.setStyleSheet(StyleManager.get_secondary_button_style())
