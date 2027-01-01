"""明文 CSV 导出的强警告对话框。

三重确认设计（缺一不可）：
1. 文案页：红字警示 + 数量确认 + 风险清单
2. 勾选页：必须勾选「我了解风险」才能继续
3. 输入页：必须输入 EXPORT 四个字母（区分大小写）确认
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from utils import design_tokens
from utils.i18n import t
from utils.icon_manager import IconManager
from utils.styles import StyleManager, ThemeManager

_CONFIRM_WORD = 'EXPORT'


class CsvWarningDialog(QDialog):
    """明文导出强警告：三页递进，任一步不满足都无法导出"""

    def __init__(self, passwords: list, parent=None):
        super().__init__(parent)
        self.passwords = passwords
        self._stage = 1
        self.setup_ui()

    def setup_ui(self):
        IconManager.set_window_icon(self)
        self.setWindowTitle(t('⚠️ 高危操作：明文导出'))
        self.setFixedSize(520, 420)
        self.setModal(True)

        self.layout_root = QVBoxLayout(self)
        self.layout_root.setSpacing(14)
        self.layout_root.setContentsMargins(28, 28, 28, 28)
        self._show_stage1()

    def _base_title(self, text: str) -> QLabel:
        title = QLabel(text)
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 14, QFont.Bold))
        title.setStyleSheet(
            f"color: {design_tokens.color(ThemeManager.current(), 'status.danger')};")
        return title

    def _clear(self):
        while self.layout_root.count():
            item = self.layout_root.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    # ---------- 第一页：风险告知 ----------

    def _show_stage1(self):
        self._clear()
        self._stage = 1
        self.layout_root.addWidget(self._base_title(t('⚠️ 这将导出完全明文的密码')))

        # 动态条数用模板 key 过表（与「请输入 {w}」同款模式）；文案分段各自成 key，HTML 结构留在调用处
        c = design_tokens.color
        body = QLabel(
            f'<div style="background:{c(ThemeManager.current(), "status.danger.soft")};'
            f'border:2px solid {c(ThemeManager.current(), "status.danger")};'
            f'border-radius:8px; padding:14px;">'
            f'<b>{t("即将导出 {n} 条密码记录为 CSV 明文文件。").replace("{n}", str(len(self.passwords)))}</b><br><br>'
            f'{t("明文 CSV 意味着：")}<br>'
            f'{t("• 任何能读取该文件的程序/人都能拿到你的<b>全部密码</b>")}<br>'
            f'{t("• 文件内容不受本应用加密保护，也无法撤回")}<br>'
            f'{t("• Excel 打开时需警惕公式注入（本应用已做防护转义）")}</div>')
        body.setWordWrap(True)
        self.layout_root.addWidget(body)

        self.layout_root.addStretch()
        self._add_nav_buttons('我了解了，继续')

    # ---------- 第二页：风险勾选 ----------

    def _show_stage2(self):
        self._clear()
        self._stage = 2
        self.layout_root.addWidget(self._base_title(t('请确认你了解以下风险')))

        self.ack_check = QCheckBox(t('我了解导出的 CSV 文件包含全部密码明文，'
                                     '并自行承担保管责任'))
        self.ack_check.setStyleSheet('font-size: 13px;')
        self.layout_root.addWidget(self.ack_check)
        self.ack_check.toggled.connect(
            lambda checked: self.continue_btn.setEnabled(checked))

        self.layout_root.addStretch()
        self.continue_btn = QPushButton(t('继续'))
        self.continue_btn.setEnabled(False)
        self.continue_btn.clicked.connect(self._show_stage3)
        self._add_nav_buttons(custom_extra=self.continue_btn)

    # ---------- 第三页：输入确认词 ----------

    def _show_stage3(self):
        self._clear()
        self._stage = 3
        self.layout_root.addWidget(self._base_title(t('最后一步：输入确认词')))

        hint = QLabel(t('输入 {w}（区分大小写）以解锁导出：').replace('{w}', _CONFIRM_WORD))
        hint.setWordWrap(True)
        self.layout_root.addWidget(hint)

        self.confirm_edit = QLineEdit()
        self.confirm_edit.setPlaceholderText(_CONFIRM_WORD)
        self.layout_root.addWidget(self.confirm_edit)
        self.confirm_hint = QLabel('')
        self.confirm_hint.setStyleSheet(
            f"color: {design_tokens.color(ThemeManager.current(), 'status.danger')};"
            'font-size: 12px;')
        self.layout_root.addWidget(self.confirm_hint)
        self.layout_root.addStretch()
        self._add_nav_buttons()

    def _verify_and_accept(self):
        """校验确认词：EXPORT 完全匹配才接受对话框（导出由 main_window 执行）"""
        if self.confirm_edit.text() != _CONFIRM_WORD:
            self.confirm_hint.setText(t('请输入 {w}（区分大小写）').replace('{w}', _CONFIRM_WORD))
            return
        self.accept()

    def _add_nav_buttons(self, continue_label='继续', custom_extra: QWidget = None):
        btn_row = QHBoxLayout()
        back_btn = QPushButton(t('← 上一步'))
        back_btn.clicked.connect(
            self._show_stage1 if self._stage == 2 else self._show_stage2)
        btn_row.addWidget(back_btn)
        btn_row.addStretch()
        if custom_extra is not None:
            custom_extra.setStyleSheet(StyleManager.get_button_style())
            btn_row.addWidget(custom_extra)
        cancel_btn = QPushButton(t('取消'))
        cancel_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        self.layout_root.addLayout(btn_row)

        # 继续按钮接线（stage1→stage2；stage3→校验确认词后通过）
        for i in range(btn_row.count()):
            w = btn_row.itemAt(i).widget()
            if isinstance(w, QPushButton) and w.text() == continue_label:
                if self._stage == 1:
                    w.clicked.connect(self._show_stage2)
                else:
                    w.clicked.connect(self._verify_and_accept)
                break
