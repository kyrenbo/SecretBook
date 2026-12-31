"""锁屏遮罩覆盖层：全窗口深色遮罩 + 主密码解锁输入。

盖在中央部件之上（raise_ + 全尺寸跟随父级），隐藏全部库内容；
解锁验证由主窗口做（data_manager.login_user），本组件只管呈现与输入。

设计决策：遮罩刻意**固定深色**、不接主题令牌——浅色主题下若跟主题走，
遮罩就不再"遮"内容（安全语义优先于主题一致性）。色值收敛为语义常量组。
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from utils.i18n import t

# 锁屏专用固定深色（不随主题）：遮罩底/面板底/面板边/正文/弱文本/输入底/按钮底/按钮悬停
LOCK_COLORS = {
    'mask_bg': '#1e2229',
    'panel_bg': '#2a2f3a',
    'panel_border': '#3d4450',
    'fg': '#e8eaf0',
    'fg_muted': '#9aa3b2',
    'input_bg': '#1e2229',
    'btn_bg': '#3b6ea5',
    'btn_hover': '#4a7fbb',
}

MASK_STYLE = f'''
QWidget#lockMask {{ background-color: {LOCK_COLORS['mask_bg']}; }}
QFrame#lockPanel {{
    background-color: {LOCK_COLORS['panel_bg']};
    border: 1px solid {LOCK_COLORS['panel_border']};
    border-radius: 12px;
}}
QLabel#lockTitle {{ color: {LOCK_COLORS['fg']}; font-size: 18px; font-weight: 600; }}
QLabel#lockUser  {{ color: {LOCK_COLORS['fg_muted']}; font-size: 13px; }}
QLabel#lockHint  {{ color: #e8a; font-size: 12px; }}
QLineEdit#lockInput {{
    background-color: {LOCK_COLORS['input_bg']}; color: {LOCK_COLORS['fg']};
    border: 1px solid {LOCK_COLORS['panel_border']}; border-radius: 6px;
    padding: 8px 12px; font-size: 14px;
}}
QPushButton#lockBtn {{
    background-color: {LOCK_COLORS['btn_bg']}; color: white;
    border: none; border-radius: 6px;
    padding: 8px 24px; font-size: 14px;
}}
QPushButton#lockBtn:hover {{ background-color: {LOCK_COLORS['btn_hover']}; }}
'''


class LockOverlayWidget(QWidget):
    """覆盖主窗口内容区的锁屏层（父级决定覆盖范围）"""

    unlock_attempted = Signal(str)   # 用户提交解锁（携带输入的主密码）

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName('lockMask')
        self.setStyleSheet(MASK_STYLE)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)

        panel = QFrame()
        panel.setObjectName('lockPanel')
        panel.setFixedWidth(360)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(28, 24, 28, 24)
        panel_layout.setSpacing(10)

        self._title = QLabel(t('🔒  已锁定'))
        self._title.setObjectName('lockTitle')
        self._title.setAlignment(Qt.AlignCenter)
        self._user_label = QLabel('')
        self._user_label.setObjectName('lockUser')
        self._user_label.setAlignment(Qt.AlignCenter)

        self._pwd_input = QLineEdit()
        self._pwd_input.setObjectName('lockInput')
        self._pwd_input.setEchoMode(QLineEdit.Password)
        self._pwd_input.setPlaceholderText(t('输入主密码解锁'))
        self._pwd_input.returnPressed.connect(self._submit)
        self._hint = QLabel('')
        self._hint.setObjectName('lockHint')
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.setWordWrap(True)

        btn_row = QHBoxLayout()
        self._btn = QPushButton(t('解锁'))
        self._btn.setObjectName('lockBtn')
        self._btn.clicked.connect(self._submit)
        btn_row.addStretch(1)
        btn_row.addWidget(self._btn)
        btn_row.addStretch(1)

        panel_layout.addWidget(self._title)
        panel_layout.addWidget(self._user_label)
        panel_layout.addWidget(self._pwd_input)
        panel_layout.addWidget(self._hint)
        panel_layout.addLayout(btn_row)
        layout.addWidget(panel)

    def _submit(self):
        pwd = self._pwd_input.text()
        if pwd:
            self.unlock_attempted.emit(pwd)

    # ---------- 状态呈现 ----------

    def engage(self, username: str):
        """进入锁定呈现：清输入、显用户名、聚焦密码框"""
        self._pwd_input.clear()
        self._hint.clear()
        self._username = username
        self._user_label.setText(self._user_text(username))
        self.show()
        self.raise_()
        self._pwd_input.setFocus()

    # ---------- 文案（全部走 t()，语言切换时由 retranslate 重设） ----------

    # 两个参数都故意不给默认值：漏传时立刻 TypeError，而不是悄悄显示成「剩余尝试次数：0」。
    @staticmethod
    def _user_text(username: str) -> str:
        return t('当前用户：{}').format(username)

    @staticmethod
    def _hint_text(remaining: int) -> str:
        return t('主密码错误，剩余尝试次数：{}').format(remaining)

    def retranslate(self):
        """语言切换：重设锁定页上所有可见文案。

        带变量的两处（当前用户、剩余次数）按最后一次呈现的状态重算；
        锁定页隐藏或尚未呈现过时，它们是空的，重设后也是空的。
        """
        self._title.setText(t('🔒  已锁定'))
        self._pwd_input.setPlaceholderText(t('输入主密码解锁'))
        self._btn.setText(t('解锁'))
        if getattr(self, '_username', None):
            self._user_label.setText(self._user_text(self._username))
        if getattr(self, '_remaining', None) is not None and self._hint.text():
            self._hint.setText(self._hint_text(self._remaining))

    def disengage(self):
        self.hide()

    def show_failure(self, remaining: int):
        """解锁失败反馈：剩余次数提示 + 全选便于重输"""
        self._remaining = remaining
        self._hint.setText(self._hint_text(remaining))
        self._pwd_input.selectAll()
        self._pwd_input.setFocus()

    def keyPressEvent(self, event):
        """Esc 不退出遮罩（真锁定：只能凭主密码解锁）"""
        if event.key() == Qt.Key_Escape:
            return
        super().keyPressEvent(event)
