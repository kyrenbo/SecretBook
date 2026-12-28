from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.icons import to_icon
from utils import design_tokens
from utils.i18n import t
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
        self.setWindowTitle(t('生成密码'))
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(24, 24, 24, 24)
        # 尺寸跟随内容：全局样式生效后复选框带 16px 指示器，写死的 360×330 装不下，
        # 五个字符集选项被整段裁掉
        layout.setSizeConstraint(QLayout.SetFixedSize)

        title = QLabel(t('🔐 生成强密码'))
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

        # 图标按钮（emoji 在部分字体下是无字形空方块；项目图标规范也要求用 SDS 单色图标）
        self.toggle_btn = QPushButton()
        self.toggle_btn.setIconSize(QSize(18, 18))
        self.toggle_btn.setToolTip(t('显示/隐藏'))
        self.toggle_btn.setAccessibleName(t('显示/隐藏'))
        self.toggle_btn.clicked.connect(self.toggle_preview)
        preview_row.addWidget(self.toggle_btn)

        self.copy_btn = QPushButton(t('复制'))
        self.copy_btn.clicked.connect(self.copy_preview)
        preview_row.addWidget(self.copy_btn)
        layout.addLayout(preview_row)

        # 长度
        length_row = QHBoxLayout()
        length_row.addWidget(QLabel(t('长度')))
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
        self.upper_cb = QCheckBox(t('大写 A-Z'))
        self.upper_cb.setChecked(True)
        self.lower_cb = QCheckBox(t('小写 a-z'))
        self.lower_cb.setChecked(True)
        self.digits_cb = QCheckBox(t('数字 0-9'))
        self.digits_cb.setChecked(True)
        self.symbols_cb = QCheckBox(t('符号 !@#'))
        self.symbols_cb.setChecked(True)
        self.no_ambiguous_cb = QCheckBox(t('排除易混淆字符 (0O1lI)'))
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
        history_row.addWidget(QLabel(t('本次生成历史')))
        self.history_combo = QComboBox()
        self.history_combo.addItem(t('（空）'), None)
        self.history_combo.currentIndexChanged.connect(self._restore_from_history)
        history_row.addWidget(self.history_combo, stretch=1)
        self.history_clear_btn = QPushButton()
        self.history_clear_btn.setIconSize(QSize(18, 18))
        self.history_clear_btn.setToolTip(t('清空生成历史'))
        self.history_clear_btn.setAccessibleName(t('清空生成历史'))
        self.history_clear_btn.clicked.connect(self._clear_history)
        history_row.addWidget(self.history_clear_btn)
        layout.addLayout(history_row)

        # 按钮
        btn_row = QHBoxLayout()
        self.regenerate_btn = QPushButton(t('换一个'))
        self.regenerate_btn.clicked.connect(self.new_candidate)
        self.use_btn = QPushButton(t('使用此密码'))
        self.use_btn.clicked.connect(self.accept_generated)
        self.cancel_btn = QPushButton(t('取消'))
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
            self.preview_edit.setPlaceholderText(t('请至少勾选一个字符集'))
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
        self._sync_eye_icon()

    def _sync_eye_icon(self):
        """遮罩态显示「眼睛」，明文态显示「划掉的眼睛」"""
        hidden = self.preview_edit.echoMode() == QLineEdit.Password
        self.toggle_btn.setIcon(to_icon('eye' if hidden else 'eye-off', _c('text.secondary')))

    def _fit_preview_row(self):
        """预览框右侧的方按钮与输入框等高——输入框高度由样式决定，样式应用后才取得到"""
        side = self.preview_edit.sizeHint().height()
        self.toggle_btn.setFixedSize(side, side)
        self.copy_btn.setFixedHeight(side)

    def copy_preview(self):
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        clipboard.setText(self.preview_edit.text())

    def accept_generated(self):
        if not self.preview_edit.text():
            QMessageBox.warning(self, t('提示'), t('请至少勾选一个字符集'))
            return
        self.password_generated.emit(self.preview_edit.text())
        self.history.clear()   # 密码已采用：其余候选属敏感残留，立即清空
        self.accept()

    def apply_styles(self):
        self.setStyleSheet(StyleManager.get_dialog_style())
        # 行距由布局控制：去掉通用输入框样式的上下外边距
        self.preview_edit.setStyleSheet(
            StyleManager.get_input_style() + '\nQLineEdit { margin: 0px; }')
        for b in (self.regenerate_btn, self.use_btn):
            b.setStyleSheet(StyleManager.get_button_style())
        for b in (self.copy_btn, self.toggle_btn, self.cancel_btn):
            b.setStyleSheet(StyleManager.get_secondary_button_style())
        self.history_clear_btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.history_clear_btn.setIcon(to_icon('trash', _c('text.secondary')))
        self._fit_preview_row()
        self._sync_eye_icon()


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
        self.setWindowTitle(t('添加密码') if not self.password_data else t('编辑密码'))
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(30, 26, 30, 26)
        # 尺寸跟随内容，不写死像素。全局样式生效后输入框带最小高度和内边距，
        # 固定的 460×640 装不下表单——底部按钮压住备注框；高 DPI 缩放下偏差更大
        layout.setSizeConstraint(QLayout.SetFixedSize)

        # 标题
        title = QLabel(t('添加新密码') if not self.password_data else t('编辑密码'))
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont('Microsoft YaHei', 15, QFont.Bold))
        title.setStyleSheet(f"color: {_c('text.secondary')}; margin-bottom: 6px;")
        layout.addWidget(title)

        form = QGridLayout()
        self._form = form
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)
        # 字段列的宽度决定对话框宽：要并排放下密码行的 输入框 + 显示/隐藏 + 生成
        form.setColumnMinimumWidth(1, 320)
        form.setColumnStretch(1, 1)

        # 网站/应用 (必填)
        self.website_edit = QLineEdit()
        self.website_edit.setPlaceholderText('如：百度、QQ、微信等（必填）')
        self._form_row(form, 0, '网站/应用', self.website_edit, required=True)

        # 分类
        self.category_combo = QComboBox()
        self.category_combo.setEditable(True)  # 允许用户输入自定义分类
        self.category_combo.addItems([
            '未分类', '工作', '本地', '个人', '全链路'
        ])
        self.category_combo.setCurrentText('未分类')  # 默认为空
        self._form_row(form, 1, '分类', self.category_combo)

        # 用户名 (必填)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText('用户名、电话或邮箱（必填）')
        self._form_row(form, 2, '账号', self.username_edit, required=True)

        # 密码 (必填)：输入框 + 显示/隐藏 + 生成
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setPlaceholderText('密码（必填）')
        self.password_edit.textChanged.connect(self._on_password_changed)

        self.show_pwd_btn = QPushButton()
        self.show_pwd_btn.setIconSize(QSize(18, 18))
        self.show_pwd_btn.setCursor(Qt.PointingHandCursor)
        self.show_pwd_btn.setToolTip('显示/隐藏密码')
        self.show_pwd_btn.setAccessibleName('显示/隐藏密码')
        self.show_pwd_btn.clicked.connect(self.toggle_password_visibility)

        self.gen_pwd_btn = QPushButton(t('生成'))
        self.gen_pwd_btn.setToolTip('打开密码生成器')
        self.gen_pwd_btn.clicked.connect(self.open_generator)

        pwd_row = QWidget()
        pwd_buttons = QHBoxLayout(pwd_row)
        pwd_buttons.setContentsMargins(0, 0, 0, 0)
        pwd_buttons.setSpacing(8)
        pwd_buttons.addWidget(self.password_edit, stretch=1)
        pwd_buttons.addWidget(self.show_pwd_btn)
        pwd_buttons.addWidget(self.gen_pwd_btn)
        self._form_row(form, 3, '密码', pwd_row, required=True)

        # 强度条（仅占字段列，紧跟密码行）
        self.strength_meter = StrengthMeter()
        self.strength_meter.setFixedHeight(16)
        form.addWidget(self.strength_meter, 4, 1)
        form.setRowMinimumHeight(4, 16)

        # TOTP 密钥（可选）
        self.totp_edit = QLineEdit()
        self.totp_edit.setPlaceholderText('Base32 密钥（可选，如 JBSWY3DPEHPK3PXP）')
        self._form_row(form, 5, '两步验证密钥', self.totp_edit)

        # 网址
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText('网站地址（可选）')
        self._form_row(form, 6, '网址', self.url_edit)

        # 备注
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText('备注信息（可选）')   # 高度见 _fit_fields
        self._form_row(form, 7, '备注', self.notes_edit)

        layout.addLayout(form)

        # 历史版本回滚按钮（编辑模式且有历史时显示，_setup_history_button 挂载）
        self.revert_btn = QPushButton(t('还原上一版本'))
        self.revert_btn.setToolTip(t('恢复本次编辑之前的密码内容'))
        self.revert_btn.clicked.connect(self.revert_previous)
        self.revert_btn.setVisible(False)
        layout.addWidget(self.revert_btn)

        # 按钮
        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)

        self.save_btn = QPushButton(t('保存'))
        self.save_btn.clicked.connect(self.validate_and_save)

        self.cancel_btn = QPushButton(t('取消'))
        self.cancel_btn.clicked.connect(self.reject)

        button_layout.addWidget(self.save_btn)
        button_layout.addWidget(self.cancel_btn)

        layout.addLayout(button_layout)

    @staticmethod
    def _form_row(form: QGridLayout, row: int, text: str, field: QWidget,
                  required: bool = False):
        """一行表单：标签右对齐并与字段垂直居中；多行字段（备注）的标签对齐首行"""
        mark = f'<span style="color:{_c("status.danger")}">*</span>' if required else ''
        label = QLabel(f'{mark}{t(text)}')
        label.setStyleSheet(f"color:{_c('text.secondary')}; font-size:13px;")
        tall = isinstance(field, QTextEdit)
        label.setAlignment((Qt.AlignTop if tall else Qt.AlignVCenter) | Qt.AlignRight)
        if tall:
            label.setContentsMargins(0, 7, 0, 0)
        form.addWidget(label, row, 0)
        form.addWidget(field, row, 1)

    def _fit_fields(self):
        """样式应用后才能定下的尺寸。

        密码行的两个按钮与输入框等高；备注框约四行高——按字体行高算，且不低于控件
        自己的最小高度。写死像素在大字体 / 高 DPI 下会偏小。
        """
        height = self.password_edit.sizeHint().height()
        self.show_pwd_btn.setFixedSize(height, height)
        self.gen_pwd_btn.setFixedHeight(height)
        lines = self.notes_edit.fontMetrics().height() * 4 + 20
        self.notes_edit.setFixedHeight(max(lines, self.notes_edit.minimumSizeHint().height()))

    def _sync_eye_icon(self):
        """遮罩态显示「眼睛」，明文态显示「划掉的眼睛」（emoji 在部分字体下是无字形空方块）"""
        hidden = self.password_edit.echoMode() == QLineEdit.Password
        self.show_pwd_btn.setIcon(to_icon('eye' if hidden else 'eye-off', _c('text.secondary')))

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
        self._sync_eye_icon()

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
                self, t('弱密码提醒'),
                f'{t("当前密码强度")}：{result["label"]}\n'
                f'{("；".join(result["suggestions"])[:80])}\n\n'
                f'{t("仍然要保存这个密码吗？")}',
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
        msg_box.setWindowTitle(t('输入验证'))
        msg_box.setText(message)
        msg_box.exec()

    def apply_styles(self):
        """应用样式"""
        self.setStyleSheet(StyleManager.get_dialog_style())
        # 通用输入框样式带上下 10px 外边距；本对话框的行距由网格统一控制，
        # 否则标签与输入框错位约 10px（外边距把字段压低，标签不动）
        input_style = StyleManager.get_input_style() + '\nQLineEdit { margin: 0px; }'
        for edit in (self.website_edit, self.username_edit, self.password_edit,
                     self.url_edit, self.totp_edit):
            edit.setStyleSheet(input_style)
        self.category_combo.setStyleSheet(
            StyleManager.get_combobox_style() + '\nQComboBox { margin: 0px; }')
        for btn in (self.show_pwd_btn, self.gen_pwd_btn, self.revert_btn, self.cancel_btn):
            btn.setStyleSheet(StyleManager.get_secondary_button_style())
        self.notes_edit.setStyleSheet(StyleManager.get_textarea_style())
        self.save_btn.setStyleSheet(StyleManager.get_button_style())
        self._fit_fields()
        self._sync_eye_icon()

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
