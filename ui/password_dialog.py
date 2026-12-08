from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from utils import design_tokens
from utils.icon_manager import IconManager
from utils.password_tools import GeneratorHistory, evaluate_strength, generate_password
from utils.styles import StyleManager, ThemeManager

# 强度条配色：score(0-4) → SDS 令牌键（红→橙黄→绿→墨绿渐进；1/2 档同为
# warning，档位差异由 label 文本区分）
_STRENGTH_TOKEN_KEYS = [
    'status.danger', 'status.warning', 'status.warning',
    'status.success', 'accent.base',
]
_STRENGTH_WIDTHS = [20, 40, 60, 80, 100]  # 占满条的百分比


def _c(key: str) -> str:
    """当前主题下的令牌色值（表单 label 内联简写）"""
    return design_tokens.color(ThemeManager.current(), key)


class StrengthMeter(QWidget):
    """密码强度条：分段进度 + 等级文字 + 悬停提示改进建议"""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # 分段条
        self._bar = QLabel()
        self._bar.setFixedHeight(6)
        self._bar.setMinimumWidth(180)
        self._bar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self._bar, stretch=1)

        # 等级文字
        self._label = QLabel('')
        self._label.setFixedWidth(36)
        self._label.setFont(QFont('Microsoft YaHei', 9))
        layout.addWidget(self._label)

        self.reset()

    def reset(self):
        self.update_strength('')

    def update_strength(self, password: str):
        """根据密码刷新强度显示；工具提示展示改进建议"""
        result = evaluate_strength(password)
        score = result['score']
        theme = ThemeManager.current()
        color = design_tokens.color(theme, _STRENGTH_TOKEN_KEYS[score])
        track = design_tokens.color(theme, 'border.subtle')
        width_pct = _STRENGTH_WIDTHS[score] if password else 0

        self._bar.setText(
            f'<div style="background:{track}; border-radius:3px; height:6px;">'
            f'<div style="background:{color}; border-radius:3px; height:6px; '
            f'width:{width_pct}%;"></div></div>')
        self._label.setText(result['label'] if password else '')
        self._label.setStyleSheet(f'color: {color};')

        tips = ('；'.join(result['suggestions']) if result['suggestions']
                else '强度良好')
        self._bar.setToolTip(f'强度：{result["label"]}（熵约 {result["entropy"]} bit）\n{tips}')

    def apply_styles(self):
        pass  # 样式内联于 update_strength 的富文本中


class PasswordGeneratorDialog(QDialog):
    """密码生成器对话框：长度滑条 + 字符集选项 → 生成并回填"""

    password_generated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.history = GeneratorHistory()
        self.setup_ui()
        self.apply_styles()
        self.regenerate()  # 打开即给出一个候选

    def setup_ui(self):
        IconManager.set_window_icon(self)
        self.setWindowTitle('生成密码')
        self.setFixedSize(360, 330)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel('🔐 生成强密码')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 14, QFont.Bold))
        title.setStyleSheet(
            f"color: {design_tokens.color(ThemeManager.current(), 'text.secondary')};")
        layout.addWidget(title)

        # 预览行
        preview_row = QHBoxLayout()
        self.preview_edit = QLineEdit()
        self.preview_edit.setEchoMode(QLineEdit.Password)
        self.preview_edit.setReadOnly(True)
        preview_row.addWidget(self.preview_edit, stretch=1)

        self.toggle_btn = QPushButton('👁')
        self.toggle_btn.setFixedWidth(36)
        self.toggle_btn.setToolTip('显示/隐藏')
        self.toggle_btn.clicked.connect(self.toggle_preview)
        preview_row.addWidget(self.toggle_btn)

        self.copy_btn = QPushButton('复制')
        self.copy_btn.clicked.connect(self.copy_preview)
        preview_row.addWidget(self.copy_btn)
        layout.addLayout(preview_row)

        # 长度
        length_row = QHBoxLayout()
        length_row.addWidget(QLabel('长度'))
        self.length_slider = QSlider(Qt.Horizontal)
        self.length_slider.setRange(8, 64)
        self.length_slider.setValue(16)
        self.length_slider.valueChanged.connect(self.regenerate)
        length_row.addWidget(self.length_slider, stretch=1)
        self.length_label = QLabel('16')
        self.length_label.setFixedWidth(28)
        length_row.addWidget(self.length_label)
        layout.addLayout(length_row)

        # 字符集
        charset_grid = QGridLayout()
        self.upper_cb = QCheckBox('大写 A-Z')
        self.upper_cb.setChecked(True)
        self.lower_cb = QCheckBox('小写 a-z')
        self.lower_cb.setChecked(True)
        self.digits_cb = QCheckBox('数字 0-9')
        self.digits_cb.setChecked(True)
        self.symbols_cb = QCheckBox('符号 !@#')
        self.symbols_cb.setChecked(True)
        self.no_ambiguous_cb = QCheckBox('排除易混淆字符 (0O1lI)')
        self.no_ambiguous_cb.setChecked(True)
        charset_grid.addWidget(self.upper_cb, 0, 0)
        charset_grid.addWidget(self.lower_cb, 0, 1)
        charset_grid.addWidget(self.digits_cb, 1, 0)
        charset_grid.addWidget(self.symbols_cb, 1, 1)
        charset_grid.addWidget(self.no_ambiguous_cb, 2, 0, 1, 2)
        layout.addLayout(charset_grid)

        for cb in (self.upper_cb, self.lower_cb, self.digits_cb,
                   self.symbols_cb, self.no_ambiguous_cb):
            cb.stateChanged.connect(self.regenerate)

        # 生成历史回选（掩码显示防旁窥；仅会话内存不落盘）
        history_row = QHBoxLayout()
        history_row.addWidget(QLabel('本次生成历史'))
        self.history_combo = QComboBox()
        self.history_combo.addItem('（空）', None)
        self.history_combo.currentIndexChanged.connect(self._restore_from_history)
        history_row.addWidget(self.history_combo, stretch=1)
        self.history_clear_btn = QPushButton('🗑')
        self.history_clear_btn.setToolTip('清空生成历史')
        self.history_clear_btn.setFixedWidth(32)
        self.history_clear_btn.clicked.connect(self._clear_history)
        history_row.addWidget(self.history_clear_btn)
        layout.addLayout(history_row)

        # 按钮
        btn_row = QHBoxLayout()
        self.regenerate_btn = QPushButton('🔄 换一个')
        self.regenerate_btn.clicked.connect(self.new_candidate)
        self.use_btn = QPushButton('使用此密码')
        self.use_btn.clicked.connect(self.accept_generated)
        self.cancel_btn = QPushButton('取消')
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.regenerate_btn)
        btn_row.addWidget(self.use_btn)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

    def _options(self) -> dict:
        return {
            'length': self.length_slider.value(),
            'use_upper': self.upper_cb.isChecked(),
            'use_lower': self.lower_cb.isChecked(),
            'use_digits': self.digits_cb.isChecked(),
            'use_symbols': self.symbols_cb.isChecked(),
            'exclude_ambiguous': self.no_ambiguous_cb.isChecked(),
        }

    def regenerate(self):
        self.length_label.setText(str(self.length_slider.value()))
        try:
            self.preview_edit.setText(generate_password(**self._options()))
        except ValueError:
            # 所有字符集被取消勾选：置空提示，等待用户勾选
            self.preview_edit.setPlaceholderText('请至少勾选一个字符集')
            self.preview_edit.clear()

    def new_candidate(self):
        """「换一个」：把当前候选压入历史（slider/checkbox 调参的预览变体不入历史），
        再生成新候选"""
        current = self.preview_edit.text()
        if current:
            self.history.add(current)
        self._refresh_history_combo()
        self.regenerate()

    def _refresh_history_combo(self):
        """历史下拉重绘：掩码显示防旁窥；恢复明文走 items()"""
        self.history_combo.blockSignals(True)
        self.history_combo.clear()
        self.history_combo.addItem('（回选历史）', None)
        for pw in self.history.items():
            self.history_combo.addItem(
                f'{GeneratorHistory.mask(pw)}  '
                f'[{evaluate_strength(pw)["label"]}]', pw)
        self.history_combo.blockSignals(False)

    def _restore_from_history(self, index: int):
        """从历史回选：密码恢复到预览框（保持当前遮罩状态）"""
        pw = self.history_combo.itemData(index)
        if pw:
            self.preview_edit.setText(pw)

    def _clear_history(self):
        self.history.clear()
        self._refresh_history_combo()

    def toggle_preview(self):
        hidden = self.preview_edit.echoMode() == QLineEdit.Password
        self.preview_edit.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)

    def copy_preview(self):
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        clipboard.setText(self.preview_edit.text())

    def accept_generated(self):
        if not self.preview_edit.text():
            QMessageBox.warning(self, '提示', '请至少勾选一个字符集')
            return
        self.password_generated.emit(self.preview_edit.text())
        self.history.clear()   # 密码已采用：其余候选属敏感残留，立即清空
        self.accept()

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        self.preview_edit.setStyleSheet(StyleManager.get_input_style())
        for b in (self.regenerate_btn, self.use_btn):
            b.setStyleSheet(StyleManager.get_button_style())
        self.copy_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.toggle_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.cancel_btn.setStyleSheet(StyleManager.get_secondary_button_style())


class PasswordDialog(QDialog):
    """密码编辑对话框"""

    def __init__(self, password_data=None, data_manager=None):
        super().__init__()
        self.password_data = password_data
        self.data_manager = data_manager
        self.setup_ui()
        self.apply_styles()

        if password_data:
            self.load_data()
            self._setup_history_button()

    def setup_ui(self):
        # 设置窗口图标
        IconManager.set_window_icon(self)
        self.setWindowTitle('添加密码' if not self.password_data else '编辑密码')
        self.setFixedSize(460, 640)  # 增加高度以容纳强度条与生成器按钮
        self.setModal(True)

        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.setContentsMargins(30, 30, 30, 30)

        # 标题
        title = QLabel('添加新密码' if not self.password_data else '编辑密码')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 16, QFont.Bold))
        title.setStyleSheet(f"color: {_c('text.secondary')}; margin-bottom: 10px;")
        layout.addWidget(title)

        # 表单
        form_layout = QFormLayout()
        form_layout.setSpacing(5)

        # 网站/应用 (必填)
        website_label = QLabel(f'<span style="color: {_c("status.danger")};">*</span>网站/应用: ')
        website_label.setFont(QFont('Microsoft YaHei', 12))
        website_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.website_edit = QLineEdit()
        self.website_edit.setPlaceholderText('如：百度、QQ、微信等（必填）')
        form_layout.addRow(website_label, self.website_edit)

        # 分类
        category_label = QLabel('分类:')
        category_label.setFont(QFont('Microsoft YaHei', 12))
        category_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.category_combo = QComboBox()
        self.category_combo.setEditable(True)  # 允许用户输入自定义分类
        self.category_combo.addItems([
            '未分类', '工作', '本地', '个人', '全链路'
        ])
        self.category_combo.setCurrentText('未分类')  # 默认为空
        form_layout.addRow(category_label, self.category_combo)

        # 用户名 (必填)
        username_label = QLabel(f'<span style="color: {_c("status.danger")};">*</span>账号: ')
        username_label.setFont(QFont('Microsoft YaHei', 12))
        username_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText('用户名、电话或邮箱（必填）')
        form_layout.addRow(username_label, self.username_edit)

        # 密码 (必填)：输入框 + 显示/隐藏 + 生成
        password_label = QLabel(f'<span style="color: {_c("status.danger")};">*</span>密码: ')
        password_label.setFont(QFont('Microsoft YaHei', 12))
        password_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setPlaceholderText('密码（必填）')
        self.password_edit.textChanged.connect(self._on_password_changed)

        self.show_pwd_btn = QPushButton('👁')
        self.show_pwd_btn.setFixedWidth(36)
        self.show_pwd_btn.setToolTip('显示/隐藏密码')
        self.show_pwd_btn.clicked.connect(self.toggle_password_visibility)

        self.gen_pwd_btn = QPushButton('🎲 生成')
        self.gen_pwd_btn.setToolTip('打开密码生成器')
        self.gen_pwd_btn.clicked.connect(self.open_generator)

        pwd_row = QHBoxLayout()
        pwd_row.addWidget(self.password_edit, stretch=1)
        pwd_row.addWidget(self.show_pwd_btn)
        pwd_row.addWidget(self.gen_pwd_btn)
        form_layout.addRow(password_label, pwd_row)

        # 强度条（跨两列）
        self.strength_meter = StrengthMeter()
        form_layout.addRow('', self.strength_meter)

        # TOTP 密钥（可选）
        totp_label = QLabel('两步验证密钥:')
        totp_label.setFont(QFont('Microsoft YaHei', 12))
        totp_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.totp_edit = QLineEdit()
        self.totp_edit.setPlaceholderText('Base32 密钥（可选，如 JBSWY3DPEHPK3PXP）')
        form_layout.addRow(totp_label, self.totp_edit)

        # 网址
        url_label = QLabel('网址:')
        url_label.setFont(QFont('Microsoft YaHei', 12))
        url_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText('网站地址（可选）')
        form_layout.addRow(url_label, self.url_edit)

        form_layout.addRow(self.totp_edit)

        # 备注
        notes_label = QLabel('备注:')
        notes_label.setFont(QFont('Microsoft YaHei', 12))
        notes_label.setStyleSheet(f"color: {_c('text.secondary')}; font-weight: 500;")

        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText('备注信息（可选）')
        self.notes_edit.setMaximumHeight(110)
        self.notes_edit.setMinimumHeight(70)
        form_layout.addRow(notes_label, self.notes_edit)

        layout.addLayout(form_layout)

        # 历史版本回滚按钮（编辑模式且有历史时显示，_setup_history_button 挂载）
        self.revert_btn = QPushButton('⏪ 还原上一版本')
        self.revert_btn.setToolTip('恢复本次编辑之前的密码内容')
        self.revert_btn.clicked.connect(self.revert_previous)
        self.revert_btn.setVisible(False)
        layout.addWidget(self.revert_btn)

        # 按钮
        button_layout = QHBoxLayout()
        button_layout.setSpacing(15)

        self.save_btn = QPushButton('保存')
        self.save_btn.clicked.connect(self.validate_and_save)

        self.cancel_btn = QPushButton('取消')
        self.cancel_btn.clicked.connect(self.reject)

        button_layout.addWidget(self.save_btn)
        button_layout.addWidget(self.cancel_btn)

        layout.addLayout(button_layout)

        self.setLayout(layout)

    def _setup_history_button(self):
        """编辑模式且有历史版本时显示回滚按钮"""
        if not (self.password_data and self.data_manager):
            return
        try:
            history = self.data_manager.get_password_history(self.password_data['id'])
        except Exception:
            history = []
        if history:
            self.revert_btn.setVisible(True)

    def revert_previous(self):
        """回滚到上一版本并关闭对话框（主窗口会刷新列表）"""
        reply = QMessageBox.question(
            self, '还原确认', '将恢复到上一版本的内容，当前输入会被丢弃。继续？',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        ok, message, _ = self.data_manager.revert_password(self.password_data['id'])
        if ok:
            QMessageBox.information(self, '还原成功', message)
            self.accept()
        else:
            QMessageBox.warning(self, '还原失败', message)

    def _on_password_changed(self, text):
        """密码输入实时刷新强度条"""
        self.strength_meter.update_strength(text)

    def toggle_password_visibility(self):
        hidden = self.password_edit.echoMode() == QLineEdit.Password
        self.password_edit.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)

    def open_generator(self):
        """打开生成器对话框，选中的密码回填输入框"""
        dialog = PasswordGeneratorDialog(self)
        dialog.password_generated.connect(self.password_edit.setText)
        dialog.exec()
        # 回填后保持强度条同步
        self._on_password_changed(self.password_edit.text())

    def validate_and_save(self):
        """验证必填项并保存"""
        # 获取必填字段的值
        website = self.website_edit.text().strip()
        username = self.username_edit.text().strip()
        password = self.password_edit.text().strip()

        # 验证必填项
        if not website:
            self.show_validation_error('请输入网站/应用名称')
            self.website_edit.setFocus()
            return

        if not username:
            self.show_validation_error('请输入用户名')
            self.username_edit.setFocus()
            return

        if not password:
            self.show_validation_error('请输入密码')
            self.password_edit.setFocus()
            return

        # 弱密码提醒（不阻止保存——由用户决定）
        result = evaluate_strength(password)
        if result['score'] <= 1:
            reply = QMessageBox.question(
                self, '弱密码提醒',
                f'当前密码强度：{result["label"]}\n'
                f'{("；".join(result["suggestions"])[:80])}\n\n'
                f'仍然要保存这个密码吗？',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply != QMessageBox.Yes:
                return

        # 验证通过，接受对话框
        self.accept()

    def show_validation_error(self, message):
        """显示验证错误消息"""
        msg_box = QMessageBox(self)
        msg_box.setStyleSheet(StyleManager.get_msg_box_style())
        msg_box.setIcon(QMessageBox.Warning)
        msg_box.setWindowTitle('输入验证')
        msg_box.setText(message)
        msg_box.exec()

    def apply_styles(self):
        """应用样式"""
        self.setStyleSheet(StyleManager.get_dialog_style())
        self.website_edit.setStyleSheet(StyleManager.get_input_style())
        self.category_combo.setStyleSheet(StyleManager.get_combobox_style())
        self.username_edit.setStyleSheet(StyleManager.get_input_style())
        self.password_edit.setStyleSheet(StyleManager.get_input_style())
        self.show_pwd_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.gen_pwd_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.url_edit.setStyleSheet(StyleManager.get_input_style())
        self.totp_edit.setStyleSheet(StyleManager.get_input_style())
        self.notes_edit.setStyleSheet(StyleManager.get_textarea_style())
        self.revert_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.save_btn.setStyleSheet(StyleManager.get_button_style())
        self.cancel_btn.setStyleSheet(StyleManager.get_secondary_button_style())

    def load_data(self):
        """加载密码数据"""
        self.website_edit.setText(self.password_data.get('website', ''))
        self.category_combo.setCurrentText(self.password_data.get('category', ''))
        self.username_edit.setText(self.password_data.get('username', ''))
        self.password_edit.setText(self.password_data.get('password', ''))
        self.totp_edit.setText(self.password_data.get('totp_secret', ''))
        self.url_edit.setText(self.password_data.get('url', ''))
        self.notes_edit.setPlainText(self.password_data.get('notes', ''))

    def get_data(self) -> dict:
        """获取表单数据"""
        return {
            'website': self.website_edit.text().strip(),
            'category': self.category_combo.currentText().strip(),
            'username': self.username_edit.text().strip(),
            'password': self.password_edit.text(),
            'url': self.url_edit.text().strip(),
            'totp_secret': self.totp_edit.text().strip(),
            'notes': self.notes_edit.toPlainText().strip()
        }
