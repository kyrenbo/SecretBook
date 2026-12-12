"""SecretBook 设计系统（SDS）——QSS 构建层。

从设计令牌生成全局应用样式（app 级 setStyleSheet 一次换装全部组件），
组件全部覆盖 hover/focus/pressed/disabled 状态。

零 Qt 依赖——纯字符串构建，测试可直接断言产物。

模板都是普通字符串（不是 f-string）：选择器的花括号写单层。
曾经按 f-string 习惯写成 {{ }}，令牌替换并不还原它们，Qt 解析失败后
整张应用样式表被静默丢弃——全局主题因此长期没有生效过。
"""
from __future__ import annotations

from .design_tokens import tokens

_FN = '{font.ui}'
_MONO = '{font.mono}'


def _s(pack: dict, template: str) -> str:
    """令牌模板渲染：{token.key} → 值。模板是普通字符串，其余花括号原样保留"""
    out = template
    for key, value in pack.items():
        out = out.replace('{' + key + '}', str(value))
    return out


def global_qss(theme: str) -> str:
    """全局应用样式表（app 级）。覆盖全部常用组件及其交互状态。"""
    p = tokens(theme)
    return _s(p, '''
/* ===== 基底 ===== */
QWidget { background: {bg.canvas}; color: {text.primary};
           font-family: {font.ui}; font-size: {size.base}; }
QMainWindow, QDialog { background: {bg.canvas}; }

/* ===== 输入框 ===== */
QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    background: {input.bg}; color: {text.primary};
    border: 1.5px solid {border.strong}; border-radius: {radius.md};
    padding: 5px 10px; font-size: {size.base};
    selection-background-color: {accent.base}; selection-color: {accent.on};
}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QPlainTextEdit:hover {
    border-color: {text.disabled};
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {
    border: 2px solid {border.focus}; background: {input.bg.focus};
    padding: 4.5px 9.5px;
}
QLineEdit:disabled, QSpinBox:disabled {
    background: {bg.surface}; color: {text.disabled};
    border-color: {border.subtle};
}
QLineEdit[echoMode="2"] { letter-spacing: 1px; }

/* ===== 下拉框 ===== */
QComboBox {
    background: {input.bg}; color: {text.primary};
    border: 1.5px solid {border.strong}; border-radius: {radius.md};
    padding: 4px 10px; min-height: {control.h};
}
QComboBox:hover { border-color: {text.disabled}; }
QComboBox:focus { border: 2px solid {border.focus}; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow {
    image: none; border-left: 5px solid transparent; border-right: 5px solid transparent;
    border-top: 6px solid {text.muted}; margin-right: 10px;
}
QComboBox QAbstractItemView {
    background: {menu.bg}; color: {text.primary};
    border: 1px solid {border.strong}; border-radius: {radius.md};
    selection-background-color: {menu.hover}; selection-color: {text.primary};
    outline: none;
}

/* ===== 按钮（默认=次级观感；主/危按钮用组件级样式） ===== */
QPushButton {
    background: {bg.raised}; color: {text.primary};
    border: 1.5px solid {border.strong}; border-radius: {radius.md};
    padding: 6px 16px; min-height: {control.h};
}
QPushButton:hover { background: {bg.canvas}; border-color: {text.muted}; }
QPushButton:pressed { background: {bg.surface}; }
QPushButton:disabled { color: {text.disabled}; border-color: {border.subtle}; }
QPushButton::menu-indicator { image: none; }

/* ===== 表格 ===== */
QTableWidget, QTableView {
    background: {bg.surface}; alternate-background-color: {table.zebra};
    color: {text.primary}; border: 1px solid {border.subtle};
    border-radius: {radius.md}; gridline-color: {border.subtle};
    selection-background-color: {table.selected}; selection-color: {text.primary};
}
QTableWidget::item, QTableView::item { padding: 4px 6px; border: none; }
QTableWidget::item:hover, QTableView::item:hover { background: {table.hover}; }
QTableWidget::item:selected, QTableView::item:selected { background: {table.selected}; }
QHeaderView::section {
    background: {table.header.bg}; color: {text.secondary};
    border: none; border-bottom: 1.5px solid {border.strong};
    padding: 6px 8px; font-weight: {weight.bold};
}
QTableCornerButton::section { background: {table.header.bg}; border: none; }

/* ===== 菜单栏与菜单 ===== */
QMenuBar { background: {bg.surface}; color: {text.primary}; }
QMenuBar::item { padding: 5px 10px; border-radius: {radius.sm}; }
QMenuBar::item:selected { background: {accent.soft}; color: {text.primary}; }
QMenu { background: {menu.bg}; color: {text.primary};
        border: 1px solid {border.strong}; border-radius: {radius.md}; padding: 4px; }
QMenu::item { padding: 6px 24px 6px 12px; border-radius: {radius.sm}; }
QMenu::item:selected { background: {menu.hover}; }
QMenu::separator { height: 1px; background: {border.subtle}; margin: 4px 8px; }

/* ===== 复选/单选 ===== */
QCheckBox, QRadioButton { spacing: 7px; color: {text.primary}; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QCheckBox::indicator {
    border: 1.5px solid {border.strong}; border-radius: {radius.sm};
    background: {input.bg};
}
QCheckBox::indicator:hover { border-color: {accent.base}; }
QCheckBox::indicator:checked {
    background: {accent.base}; border-color: {accent.base};
    image: none;
}
QRadioButton::indicator {
    border: 1.5px solid {border.strong}; border-radius: {radius.pill};
    background: {input.bg};
}
QRadioButton::indicator:checked {
    background: {accent.base}; border: 4px solid {input.bg};
    outline: 1.5px solid {accent.base};
}

/* ===== 滑杆 ===== */
QSlider::groove:horizontal {
    height: 5px; background: {border.strong}; border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 16px; height: 16px; margin: -6px 0;
    background: {accent.base}; border-radius: {radius.pill};
}
QSlider::handle:horizontal:hover { background: {accent.hover}; }
QSlider::sub-page:horizontal { background: {accent.soft}; border-radius: 3px; }

/* ===== 滚动条 ===== */
QScrollBar:vertical { background: {scrollbar.track}; width: 10px; margin: 2px; }
QScrollBar::handle:vertical {
    background: {scrollbar.thumb}; border-radius: 4px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: {scrollbar.thumb.hover}; }
QScrollBar:horizontal { background: {scrollbar.track}; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal {
    background: {scrollbar.thumb}; border-radius: 4px; min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: {scrollbar.thumb.hover}; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }

/* ===== 提示/状态栏/分组框 ===== */
QToolTip {
    background: {menu.bg}; color: {text.primary};
    border: 1px solid {border.strong}; border-radius: {radius.sm};
    padding: 4px 8px; font-size: {size.sm};
}
QStatusBar { background: {bg.surface}; color: {text.muted}; }
QStatusBar QLabel { background: transparent; }
QGroupBox {
    border: 1px solid {border.subtle}; border-radius: {radius.md};
    margin-top: 10px; padding-top: 6px; color: {text.secondary};
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QLabel { background: transparent; }
QProgressBar {
    background: {bg.surface}; border: 1px solid {border.subtle};
    border-radius: {radius.sm}; text-align: center; color: {text.secondary};
}
QProgressBar::chunk { background: {accent.base}; border-radius: {radius.sm}; }
'''.replace(_FN, str(p['font.ui'])).replace(_MONO, str(p['font.mono'])))


def primary_button_qss(theme: str) -> str:
    """主强调按钮（组件级；app 全局样式之上的特殊化）"""
    p = tokens(theme)
    return _s(p, '''
QPushButton {
    background: {accent.base}; color: {accent.on};
    border: 1.5px solid {accent.base}; border-radius: {radius.md};
    padding: 6px 16px; font-weight: {weight.bold};
}
QPushButton:hover { background: {accent.hover}; border-color: {accent.hover}; }
QPushButton:pressed { background: {accent.pressed}; border-color: {accent.pressed}; }
QPushButton:disabled { background: {text.disabled}; border-color: {text.disabled}; }
''')


def danger_button_qss(theme: str) -> str:
    """危险动作按钮（组件级）"""
    p = tokens(theme)
    return _s(p, '''
QPushButton {
    background: {status.danger}; color: {text.inverse};
    border: 1.5px solid {status.danger}; border-radius: {radius.md};
    padding: 6px 16px; font-weight: {weight.bold};
}
QPushButton:hover { background: {status.danger.soft}; color: {status.danger};
                    border-color: {status.danger}; }
QPushButton:pressed { background: {status.danger}; color: {text.inverse}; }
''')


def status_text_qss(theme: str, kind: str) -> str:
    """状态文字色（success/warning/danger/info）——供代码取色"""
    p = tokens(theme)
    return str(p[f'status.{kind}'])
