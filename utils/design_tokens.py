"""SecretBook 设计系统（SDS）——设计令牌层。

一个「主题」是一套完整的设计语言，不只是色板：
- 色彩令牌：画布/表面三级层次、文本四级层次、边框两级、accent 四态、
  状态色四族（success/warning/danger/info，各带 soft 背景）、表格/菜单/滚动条专用
- 字体令牌：UI 字族 + 等宽字族（TOTP 验证码）、字号阶梯、字重
- 几何令牌：圆角阶梯、间距节奏、控件高度
- 动效令牌：时长阶梯、缓动曲线

一个主题包（THEMES[name]）必须定义全部令牌键——validate() 强制校验，
缺任何一键即报错（杜绝 v1.5.0 浅色主题占位符静默坏死类事故）。

本模块零 Qt 依赖。
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# 令牌键全集（主题包必须逐键定义）
# ---------------------------------------------------------------------------

COLOR_KEYS = (
    # 画布与表面（三级层次：窗口底 / 卡片底 / 浮起元素底）
    'bg.canvas', 'bg.surface', 'bg.raised',
    # 文本（四级层次 + 反色）
    'text.primary', 'text.secondary', 'text.muted', 'text.disabled',
    'text.inverse',
    # 边框
    'border.strong', 'border.subtle', 'border.focus',
    # 输入控件
    'input.bg', 'input.bg.focus',
    # 主强调色四态 + 柔和背景 + 其上文字
    'accent.base', 'accent.hover', 'accent.pressed', 'accent.soft', 'accent.on',
    # 状态色四族（本体 + 柔和背景 + 悬停/按压——按钮四态 QSS 用）
    'status.success', 'status.success.soft', 'status.success.hover', 'status.success.pressed',
    'status.warning', 'status.warning.soft', 'status.warning.hover', 'status.warning.pressed',
    'status.danger', 'status.danger.soft', 'status.danger.hover', 'status.danger.pressed',
    'status.info', 'status.info.soft', 'status.info.hover', 'status.info.pressed',
    # 中性动作色（查看等次级操作按钮的三态）
    'neutral', 'neutral.hover', 'neutral.pressed',
    # 表格
    'table.header.bg', 'table.zebra', 'table.hover', 'table.selected',
    # 菜单与悬浮
    'menu.bg', 'menu.hover',
    # 滚动条
    'scrollbar.track', 'scrollbar.thumb', 'scrollbar.thumb.hover',
    # 窗口/对话框
    'window.title.fg',
)

TYPO_KEYS = (
    'font.ui', 'font.mono',
    'size.xs', 'size.sm', 'size.base', 'size.lg', 'size.xl',
    'weight.bold',
)

GEOMETRY_KEYS = (
    'radius.sm', 'radius.md', 'radius.lg', 'radius.pill',
    'space.1', 'space.2', 'space.3', 'space.4', 'space.5',
    'control.h',
)

MOTION_KEYS = ('dur.fast', 'dur.normal', 'dur.slow', 'easing')

HEX_RE = re.compile(r'^#[0-9a-fA-F]{6}$')


class ThemeValidationError(ValueError):
    """主题包不完整或非法"""


def _valid_color(value) -> bool:
    v = str(value)
    return bool(HEX_RE.match(v)) or v == 'transparent'


def validate(pack: dict, name: str) -> None:
    """主题包完整性校验：颜色令牌逐键存在且为合法值；其余逐键存在非空。"""
    missing = [k for k in COLOR_KEYS if k not in pack]
    if missing:
        raise ThemeValidationError(f'主题 {name!r} 缺少颜色令牌: {missing}')
    bad = [k for k in COLOR_KEYS if not _valid_color(pack[k])]
    if bad:
        raise ThemeValidationError(
            f'主题 {name!r} 颜色令牌非法（需 #rrggbb 或 transparent）: {bad}')
    for key in TYPO_KEYS + GEOMETRY_KEYS + MOTION_KEYS:
        if not str(pack.get(key, '')).strip():
            raise ThemeValidationError(f'主题 {name!r} 缺少令牌: {key}')


# ---------------------------------------------------------------------------
# 主题包：light / dark（完整令牌赋值）
# 浅色为修复版（v1.5.0 起占位符静默坏死——本次以真实色值重建）
# ---------------------------------------------------------------------------

THEMES: dict[str, dict] = {
    'light': {
        # 画布与表面
        'bg.canvas': '#f4f6f8', 'bg.surface': '#ffffff', 'bg.raised': '#ffffff',
        # 文本
        'text.primary': '#1e2530', 'text.secondary': '#3d4756',
        'text.muted': '#778392', 'text.disabled': '#aab3bf',
        'text.inverse': '#ffffff',
        # 边框
        'border.strong': '#c9d1dc', 'border.subtle': '#e3e8ee', 'border.focus': '#1e7a46',
        # 输入
        'input.bg': '#ffffff', 'input.bg.focus': '#fbfdfb',
        # 主强调（墨绿）
        'accent.base': '#1e7a46', 'accent.hover': '#186639', 'accent.pressed': '#125231',
        'accent.soft': '#e2f1e8', 'accent.on': '#ffffff',
        # 状态色
        'status.success': '#1e7a46', 'status.success.soft': '#e2f1e8',
        'status.success.hover': '#186639', 'status.success.pressed': '#125231',
        'status.warning': '#b45309', 'status.warning.soft': '#fdf0dd',
        'status.warning.hover': '#9c4708', 'status.warning.pressed': '#833b06',
        'status.danger': '#c2352f', 'status.danger.soft': '#fce8e7',
        'status.danger.hover': '#a52c27', 'status.danger.pressed': '#882420',
        'status.info': '#2563eb', 'status.info.soft': '#e3edfd',
        'status.info.hover': '#1f51c2', 'status.info.pressed': '#19429e',
        # 中性（沿用 v1.x 查看按钮的既有灰，观感零回归）
        'neutral': '#6c757d', 'neutral.hover': '#5a6268', 'neutral.pressed': '#545b62',
        # 表格
        'table.header.bg': '#eef1f4', 'table.zebra': '#f7f9fa', 'table.hover': '#e9f2ec',
        'table.selected': '#d7eadd',
        # 菜单
        'menu.bg': '#ffffff', 'menu.hover': '#e2f1e8',
        # 滚动条
        'scrollbar.track': 'transparent', 'scrollbar.thumb': '#c3ccd6',
        'scrollbar.thumb.hover': '#a6b1bd',
        # 窗口标题
        'window.title.fg': '#14352a',
        # 字体
        'font.ui': "'Microsoft YaHei', 'Segoe UI', Arial, sans-serif",
        'font.mono': "'Consolas', 'Courier New', monospace",
        'size.xs': '10px', 'size.sm': '12px', 'size.base': '13px',
        'size.lg': '15px', 'size.xl': '18px',
        'weight.bold': '600',
        # 几何
        'radius.sm': '4px', 'radius.md': '8px', 'radius.lg': '12px', 'radius.pill': '16px',
        'space.1': '4px', 'space.2': '8px', 'space.3': '12px',
        'space.4': '16px', 'space.5': '24px',
        'control.h': '30px',
        # 动效
        'dur.fast': '120ms', 'dur.normal': '180ms', 'dur.slow': '260ms',
        'easing': 'ease-in-out',
    },
    'dark': {
        'bg.canvas': '#14171c', 'bg.surface': '#1d2129', 'bg.raised': '#242933',
        'text.primary': '#e6eaf0', 'text.secondary': '#c0c8d2',
        'text.muted': '#8b95a3', 'text.disabled': '#5c6673',
        'text.inverse': '#10141a',
        'border.strong': '#3a4150', 'border.subtle': '#2a303b', 'border.focus': '#3aa564',
        'input.bg': '#20252e', 'input.bg.focus': '#252b35',
        'accent.base': '#3aa564', 'accent.hover': '#48b873', 'accent.pressed': '#2f8a52',
        'accent.soft': '#1e3328', 'accent.on': '#08130c',
        'status.success': '#48b873', 'status.success.soft': '#1e3328',
        'status.success.hover': '#55c581', 'status.success.pressed': '#3a9c61',
        'status.warning': '#e09a3e', 'status.warning.soft': '#332918',
        'status.warning.hover': '#eaa954', 'status.warning.pressed': '#c8862f',
        'status.danger': '#e06058', 'status.danger.soft': '#371e1d',
        'status.danger.hover': '#e8736c', 'status.danger.pressed': '#c94f48',
        'status.info': '#5a90e8', 'status.info.soft': '#1c2a42',
        'status.info.hover': '#6c9deb', 'status.info.pressed': '#4d7fce',
        'neutral': '#6b7684', 'neutral.hover': '#7c8795', 'neutral.pressed': '#59626e',
        'table.header.bg': '#21262e', 'table.zebra': '#191d24', 'table.hover': '#22302a',
        'table.selected': '#284436',
        'menu.bg': '#20242d', 'menu.hover': '#1e3328',
        'scrollbar.track': 'transparent', 'scrollbar.thumb': '#3a4150',
        'scrollbar.thumb.hover': '#4d5566',
        'window.title.fg': '#e6f0ea',
        'font.ui': "'Microsoft YaHei', 'Segoe UI', Arial, sans-serif",
        'font.mono': "'Consolas', 'Courier New', monospace",
        'size.xs': '10px', 'size.sm': '12px', 'size.base': '13px',
        'size.lg': '15px', 'size.xl': '18px',
        'weight.bold': '600',
        'radius.sm': '4px', 'radius.md': '8px', 'radius.lg': '12px', 'radius.pill': '16px',
        'space.1': '4px', 'space.2': '8px', 'space.3': '12px',
        'space.4': '16px', 'space.5': '24px',
        'control.h': '30px',
        'dur.fast': '120ms', 'dur.normal': '180ms', 'dur.slow': '260ms',
        'easing': 'ease-in-out',
    },
}


def tokens(theme: str) -> dict:
    """取主题包副本（防调用方改写全局）"""
    if theme not in THEMES:
        raise ThemeValidationError(f'未知主题: {theme!r}')
    return dict(THEMES[theme])


def color(theme: str, key: str) -> str:
    """取单个颜色令牌——未知键直接报错，不留静默空串"""
    if theme not in THEMES:
        raise ThemeValidationError(f'未知主题: {theme!r}')
    try:
        return THEMES[theme][key]
    except KeyError:
        raise ThemeValidationError(f'主题 {theme!r} 无令牌: {key!r}') from None
