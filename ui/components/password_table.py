from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from utils import design_tokens
from utils.styles import ThemeManager


class PasswordTableWidget(QTableWidget):
    """密码表格组件"""

    # 信号定义
    password_copied = Signal(str)
    clipboard_password_copied = Signal(str)  # 携带密码原文，供主窗口做自动清空
    password_edit_requested = Signal(dict)
    entry_detail_requested = Signal(dict)  # 双击条目查看详情
    password_delete_requested = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
        self.apply_styles()
        ThemeManager.on_change(lambda _theme: self.apply_styles())

    def setup_ui(self):
        """设置UI"""
        self.setColumnCount(8)  # 增加一列
        self.setHorizontalHeaderLabels([
            '序号', '网站/应用', '分类', '用户名', '密码', '网址', '备注', '操作'
        ])

        # 设置表格不可编辑
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)

        # 点击表头排序（网站/分类/用户名等文本列按字典序，序号按数值）
        self.setSortingEnabled(True)
        self.itemDoubleClicked.connect(self._on_double_clicked)
        self.itemActivated.connect(self._on_double_clicked)

        # 设置行高
        self.verticalHeader().setDefaultSectionSize(42)
        self.verticalHeader().setVisible(False)

        # 设置列宽
        self.setup_column_widths()

    def setup_column_widths(self):
        """设置列宽"""
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)  # 序号列固定宽度
        header.resizeSection(0, 60)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)  # 网站/应用
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)  # 分类
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)  # 用户名
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)  # 密码
        header.setSectionResizeMode(5, QHeaderView.Stretch)  # 网址
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)  # 备注
        header.setSectionResizeMode(7, QHeaderView.Fixed)  # 操作列固定宽度
        header.resizeSection(7, 150)

    def apply_styles(self):
        """应用样式（SDS 令牌驱动，主题切换时由 ThemeManager 回调重刷）"""
        t = design_tokens.tokens(ThemeManager.current())
        self.setStyleSheet(f"""
            QTableWidget {{
                border: 1px solid {t['border.strong']};
                border-radius: {t['radius.md']};
                background-color: {t['bg.surface']};
                gridline-color: {t['border.subtle']};
                font-family: {t['font.ui']};
                font-size: {t['size.base']};
                selection-background-color: transparent;
            }}
            QTableWidget::item {{
                padding: 4px 12px;
                border-bottom: 1px solid {t['border.subtle']};
                min-height: 40px;
                selection-background-color: transparent;
            }}
            QTableWidget::item:selected {{
                background-color: transparent;
                color: inherit;
            }}
            QTableWidget::item:focus {{
                background-color: transparent;
                outline: none;
            }}
            QHeaderView::section {{
                background-color: {t['table.header.bg']};
                padding: {t['space.3']} 10px;
                border: none;
                border-bottom: 2px solid {t['border.strong']};
                font-weight: {t['weight.bold']};
                color: {t['text.secondary']};
                min-height: 35px;
            }}
        """)

    def update_data(self, passwords):
        """更新表格数据（灌数据期间禁用排序，完成后恢复既有排序状态）"""
        sorting_on = self.isSortingEnabled()
        sort_column = self.horizontalHeader().sortIndicatorSection()
        sort_order = self.horizontalHeader().sortIndicatorOrder()

        self.setSortingEnabled(False)
        self.setRowCount(len(passwords))
        for row, password in enumerate(passwords):
            self.populate_row(row, password)

        if sorting_on:
            self.setSortingEnabled(True)
            self.sortItems(sort_column, sort_order)

    def populate_row(self, row, password):
        """填充行数据"""
        # 序号（存数值供排序按数值比较）
        sequence_item = QTableWidgetItem()
        sequence_item.setData(Qt.EditRole, row + 1)
        sequence_item.setTextAlignment(Qt.AlignCenter)
        self.setItem(row, 0, sequence_item)

        # 网站/应用
        self.setItem(row, 1, QTableWidgetItem(password.get('website', '')))

        # 分类
        category_item = QTableWidgetItem(password.get('category', '未分类'))
        category_item.setTextAlignment(Qt.AlignCenter)
        self.setItem(row, 2, category_item)

        # 用户名
        self.setItem(row, 3, QTableWidgetItem(password.get('username', '')))

        # 密码（隐藏显示）
        password_item = QTableWidgetItem('••••••••')
        password_item.setData(Qt.UserRole, password.get('password', ''))
        self.setItem(row, 4, password_item)

        # 网址
        self.setItem(row, 5, QTableWidgetItem(password.get('url', '')))

        # 备注
        notes = password.get('notes', '')
        if len(notes) > 20:
            notes = notes[:20] + '...'
        self.setItem(row, 6, QTableWidgetItem(notes))

        # 操作按钮
        self.create_action_buttons(row, password)

    def create_action_buttons(self, row, password):
        """创建操作按钮"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(2)

        # 四按钮共用骨架，角色色走 SDS 令牌三态（info=复制 neutral=查看 success=编辑 danger=删除）
        t = design_tokens.tokens(ThemeManager.current())

        def styled_button(icon, tip, role, cb):
            btn = QPushButton(icon)
            btn.setToolTip(tip)
            btn.setFixedSize(32, 28)
            btn.setStyleSheet(f"""
                QPushButton {{
                    border: none;
                    border-radius: {t['radius.sm']};
                    font-size: 11px;
                    font-weight: 500;
                    margin: 1px;
                    min-width: 28px;
                    min-height: 28px;
                    background-color: {t[role]};
                    color: {t['text.inverse']};
                }}
                QPushButton:hover {{
                    background-color: {t[role + '.hover']};
                    transform: translateY(-1px);
                }}
                QPushButton:pressed {{
                    background-color: {t[role + '.pressed']};
                }}
            """)
            btn.clicked.connect(cb)
            layout.addWidget(btn)

        styled_button('📋', '复制密码', 'status.info',
                      lambda: self.copy_password(password.get('password', '')))
        styled_button('👁️', '查看密码', 'neutral',
                      lambda: self.toggle_password_visibility(row))
        styled_button('✏️', '编辑', 'status.success',
                      lambda: self.password_edit_requested.emit(password))
        styled_button('🗑️', '删除', 'status.danger',
                      lambda: self.password_delete_requested.emit(password))

        widget._entry_ref = password
        self.setCellWidget(row, 7, widget)

    def _on_double_clicked(self, item):
        """双击条目 → 发出详情请求（按当前排序后的行取回数据）"""
        row = item.row()
        widget = self.cellWidget(row, 7)
        entry = getattr(widget, '_entry_ref', None) if widget else None
        if entry:
            self.entry_detail_requested.emit(entry)

    def copy_password(self, password):
        """复制密码到剪贴板"""
        clipboard = QApplication.clipboard()
        clipboard.setText(password)
        self.password_copied.emit('密码已复制到剪贴板')
        if password:
            self.clipboard_password_copied.emit(password)

    def toggle_password_visibility(self, row):
        """切换密码可见性"""
        item = self.item(row, 4)  # 密码列索引改为4
        if item:
            current_text = item.text()
            real_password = item.data(Qt.UserRole)

            if current_text == '••••••••':
                item.setText(real_password)
            else:
                item.setText('••••••••')
