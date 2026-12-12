"""密码健康报告对话框（只读展示扫描结果）"""

from datetime import datetime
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

from ui.background import run_in_background
from utils import design_tokens
from utils.health_report import scan_password_health
from utils.hibp import check_passwords_bulk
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
    """密码健康报告：总分卡片 + 弱密码清单 + 复用清单 + 泄露检查（后台）"""

    def __init__(self, passwords: list, parent=None):
        super().__init__(parent)
        self.passwords = passwords
        self.result = scan_password_health(passwords)
        self._hibp_task = None      # 进行中的泄露检查任务号（None = 没在跑）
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
        self._hibp_btn = QPushButton(t('🔍 检查泄露库（HIBP k-匿名）'))
        self._hibp_btn.clicked.connect(self._start_hibp_check)
        content_layout.addWidget(self._hibp_btn)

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
                        f'<b>{escape(entry.get("website", ""))}</b> · '
                        f'{escape(entry.get("username", ""))}'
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
                    suggestion = ('；' + '；'.join(strength['suggestions'][:1])
                                  if strength['suggestions'] else '')
                    row = QLabel(
                        f'<b>{escape(entry.get("website", ""))}</b> · '
                        f'{escape(entry.get("username", ""))}'
                        f'<div style="color:{c(theme, "status.danger")}; font-size:11px;">'
                        f'强度：{strength["label"]}（熵约 {strength["entropy"]} bit）'
                        f'{escape(suggestion)}</div>')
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
                    sites = '、'.join({escape(e.get('website', ''))
                                      for e in group['entries']})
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

    # ---------- HIBP 泄露检查 ----------

    def _start_hibp_check(self):
        """泄露检查放后台线程。

        此前同步跑在 GUI 线程：每个哈希前缀一次网络请求、实测约 1 秒——50 条密码就是
        50 秒的「未响应」窗口。对话框在检查完成前被关掉也没关系：结果经长驻信号载体
        回到主线程，接收方已销毁时连接自动断开。
        """
        if self._hibp_task is not None:
            return
        self._hibp_btn.setEnabled(False)
        self._hibp_btn.setText(t('检查中…'))
        self._hibp_task = run_in_background(
            check_passwords_bulk, self.passwords,
            on_done=self._on_hibp_done, on_progress=self._on_hibp_progress,
            progress_kwarg='on_progress')

    def _on_hibp_progress(self, task_id, progress):
        if task_id != self._hibp_task:
            return          # 载体上别的任务的结果
        done, total = progress
        self._hibp_btn.setText(t('检查中… {}/{}').format(done, total))

    def _on_hibp_done(self, task_id, result):
        if task_id != self._hibp_task:
            return
        if isinstance(result, Exception):
            self._hibp_fail(f'检查失败：{result}')
            return
        if result.get('error'):
            self._hibp_fail(result['error'])   # 网络不可得：原位提示并允许重试
            return

        pwned = result['pwned']
        theme = ThemeManager.current()
        c = design_tokens.color
        tone = 'status.danger' if pwned else 'status.success'
        # 只报「发现 N 条」不可操作——把命中的站点和全球出现次数列出来
        lines = ''.join(
            f'<div style="color:{c(theme, tone)}; font-size:12px;">• '
            f'{escape(p["website"])}：全球出现 {p["count"]:,} 次</div>'
            for p in pwned)
        row = QLabel(
            f'<b>泄露检查完成：</b>检查 {result["checked"]} 条，'
            f'发现 {len(pwned)} 条已知泄露'
            + ('<div style="font-size:11px;">（次数为该密码在全球泄露事件中的出现次数）</div>'
               if pwned else '')
            + lines)
        row.setWordWrap(True)
        row.setStyleSheet(
            f'background:{c(theme, tone + ".soft")};'
            f' border:1px solid {c(theme, tone)};'
            ' border-radius:6px; padding:8px;')
        self._content_layout.insertWidget(self._content_layout.indexOf(self._hibp_btn), row)
        self._hibp_btn.deleteLater()
        self._hibp_btn = None
        self._hibp_task = None

    def _hibp_fail(self, message):
        """失败原位提示并恢复按钮（此前异常路径按钮永久禁用，没法重试）"""
        self._hibp_btn.setText(message)
        self._hibp_btn.setEnabled(True)
        self._hibp_task = None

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
