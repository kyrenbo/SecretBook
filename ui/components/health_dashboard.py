"""健康仪表盘——SDS 工作台第二页（D 范式：安全价值前置）。

首屏总览：健康大分 + 风险统计卡 + 「需要处理」行动清单（优先级排序，
每条可一键定位到列表条目）。数据全部来自 utils.health_report.scan_password_health
（与 CLI/报告同口径，纯函数可测）。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar, QVBoxLayout, QWidget

from utils import design_tokens
from utils.health_report import scan_password_health
from utils.styles import ThemeManager


class HealthDashboardWidget(QWidget):
    """安全总览页（rail「健康」按钮的目标页）"""

    locate_requested = Signal(dict)   # 点击行动项 → 跳回列表页并选中该条目

    def __init__(self, parent=None):
        super().__init__(parent)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(22, 18, 22, 18)
        self._root.setSpacing(14)
        self._empty = QLabel('加载中…')

    # ---------- 数据 ----------

    def rebuild(self, passwords: list):
        """用最新密码数据重绘整页"""
        pack = design_tokens.tokens(ThemeManager.current())
        report = scan_password_health(passwords)
        stale = self._stale_entries(passwords)
        totp_n = sum(1 for e in passwords if e.get('totp_secret'))

        self._clear()
        self._hero(report, pack)
        self._cards(report, stale, totp_n, pack)
        self._actions(report, stale, pack)

    # ---------- 区块 ----------

    def _hero(self, report: dict, pack: dict):
        hero = QWidget()
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(20, 16, 20, 16)
        hl.setSpacing(20)

        score = report['health_score']
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(score)
        bar.setFormat(f'{score}')
        bar.setFixedWidth(120)
        bar.setFixedHeight(26)
        # 注意：只有 f-string 里的 {{ }} 才会还原成 { }；普通字符串里写 }} 就是字面量，
        # 整段 QSS 会解析失败（「Could not parse stylesheet」）——此前最后一行正是如此
        bar.setStyleSheet(
            f"QProgressBar {{ background:{pack['bg.surface']};"
            f'border:1px solid {pack["border.subtle"]}; border-radius:8px;'
            f'font-weight:700; font-size:13px; color:{pack["text.primary"]};}}'
            f'QProgressBar::chunk {{ background:{pack["accent.base"]};'
            'border-radius:7px; }')
        hl.addWidget(bar)

        label = QLabel()
        label.setTextFormat(Qt.RichText)
        worst = self._worst_action_text(report)
        tone = pack['status.danger'] if report['issues_count'] else pack['status.success']
        label.setText(
            f"<b style='font-size:15px;color:{pack['text.primary']}'>"
            f"{'需要处理 ' + str(report['issues_count']) + ' 项' if report['issues_count'] else '全部健康'}</b>"
            f"<br><span style='color:{pack['text.muted']};font-size:12px'>{worst}</span>"
            f"<br><span style='color:{tone};font-size:11px'>与 CLI/健康报告同口径实时计算</span>")
        hl.addWidget(label, stretch=1)
        self._root.addWidget(hero)

    def _cards(self, report: dict, stale: list, totp_n: int, pack: dict):
        row = QWidget()
        grid = QHBoxLayout(row)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        cells = (
            (str(len(report['weak'])), '弱密码', pack['status.danger']),
            (str(len(stale)), f'超龄（>{90} 天）', pack['status.warning']),
            (f'{totp_n} / {report["total"]}', '已启用 2FA', pack['status.info']),
        )
        for num, cap, color in cells:
            card = QWidget()
            card.setObjectName('sbCard')
            # 带选择器：不写选择器时背景、描边、圆角会级联到卡内每个标签，
            # 数字和说明各自被套上一层圆角框
            card.setStyleSheet(
                f"QWidget#sbCard {{ background:{pack['bg.surface']};"
                f'border:1px solid {pack["border.subtle"]}; border-radius:12px; }}')
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 10)
            n = QLabel(num)
            n.setStyleSheet(f'font-size:21px; font-weight:800; color:{color};')
            cap_l = QLabel(cap)
            cap_l.setStyleSheet(f"color:{pack['text.muted']}; font-size:11px;")
            cl.addWidget(n)
            cl.addWidget(cap_l)
            grid.addWidget(card, stretch=1)
        self._root.addWidget(row)

    def _actions(self, report: dict, stale: list, pack: dict):
        cap = QLabel('需要处理（按优先级；双击定位条目）')
        cap.setStyleSheet(f"color:{pack['text.muted']}; font-size:11px;")
        self._root.addWidget(cap)

        self._list = QListWidget()
        self._list.setSpacing(3)
        self._list.itemDoubleClicked.connect(self._locate)

        def add_row(widget: QWidget):
            item = QListWidgetItem()
            item.setSizeHint(widget.sizeHint())
            self._list.addItem(item)
            self._list.setItemWidget(item, widget)

        # 1) 超龄（最优先）
        for e in stale[:5]:
            age = self._age_days(e)
            add_row(self._row(f'更换 {e.get("website", "?")} 密码'
                              f'（超龄 {age} 天）',
                              pack['status.danger'], pack['status.danger.soft'],
                              '立即', e))
        # 2) 弱密码（排除已列超龄）
        stale_ids = {id(e) for e in stale}
        for e, result in report['weak'][:5]:
            if id(e) in stale_ids:
                continue
            add_row(self._row(f'加强 {e.get("website", "?")} 密码'
                              f'（弱 {result["score"] * 25}）',
                              pack['status.warning'], pack['status.warning.soft'],
                              '建议', e))
        # 3) 复用
        for group in report['reused'][:3]:
            sites = '、'.join(sorted({x.get('website', '?') for x in group['entries']}))
            add_row(self._row(f'解除密码复用：{sites}',
                              pack['status.info'], pack['status.info.soft'],
                              '风险', group['entries'][0]))

        if not stale and not report['weak'] and not report['reused']:
            empty = QListWidgetItem('✓ 没有需要处理的项目')
            self._list.addItem(empty)
        self._root.addWidget(self._list, stretch=1)

    def _row(self, text: str, color: str, soft: str, tag: str, entry: dict) -> QWidget:
        w = QWidget()
        w.setObjectName('sbAction')
        w.setStyleSheet(f'QWidget#sbAction {{ background:{soft}; border-radius:9px; }}')
        h = QHBoxLayout(w)
        h.setContentsMargins(12, 7, 12, 7)
        tag_l = QLabel(tag)
        tag_l.setStyleSheet(f'color:{color}; font-weight:700; font-size:10px;')
        h.addWidget(tag_l)
        body = QLabel(text)
        body.setStyleSheet(f'color:{color}; font-size:12px;')
        h.addWidget(body, stretch=1)
        go = QLabel('双击定位 →')
        go.setStyleSheet(f'color:{color}; font-size:10px;')
        h.addWidget(go)
        w.entry = entry   # 供 _locate 读取
        return w

    def _locate(self, item: QListWidgetItem):
        widget = self._list.itemWidget(item)
        entry = getattr(widget, 'entry', None)
        if entry:
            self.locate_requested.emit(dict(entry))

    # ---------- 助手 ----------

    @staticmethod
    def _stale_entries(passwords: list) -> list:
        from utils.health_report import get_password_age_report
        return [pair[0] for pair in get_password_age_report(passwords)]

    @staticmethod
    def _age_days(e: dict) -> int:
        from utils.health_report import _entry_age_days
        return _entry_age_days(e) or 0

    @staticmethod
    def _worst_action_text(report: dict) -> str:
        if report['weak']:
            worst = report['weak'][0]
            return f"最弱：{worst[0].get('website', '?')}（建议先处理）"
        if report['reused']:
            return '存在密码复用，建议逐一解除'
        return '没有发现风险项'

    def _clear(self):
        while self._root.count():
            item = self._root.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
