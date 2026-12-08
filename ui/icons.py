"""SDS 图标系统——单色线性 SVG（1.5px 描边，随主题染色）。

- `icon_svg(name, color)`：纯字符串构建（零 Qt 依赖，可直接测试）
- `to_icon(name, color, size)`：懒加载 QtSvg 渲染为 QIcon（运行时用）

设计规范：24×24 网格、stroke=currentColor 语义改为注入色、圆帽圆角。
emoji 图标自 v1.6.x 起全面废弃。
"""
from __future__ import annotations

# 24×24 线性图标注册表（name -> path/shape 片段，stroke 由模板注入）
_PATHS: dict[str, str] = {
    # 品牌与导航
    'shield': '<path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z"/>'
              '<path d="M9 12l2 2 4-4"/>',
    'list': '<rect x="4" y="4" width="16" height="16" rx="3"/>'
            '<path d="M9 12l2 2 4-4"/>',
    'pulse': '<path d="M3 12h4l2-7 4 14 2-7h6"/>',
    'clock': '<circle cx="12" cy="12" r="8"/><path d="M12 8v5l3 3"/>',
    'gear': '<circle cx="12" cy="12" r="3"/>'
            '<path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6l2.1 2.1'
            'm0-12.8l-2.1 2.1M7.7 16.3l-2.1 2.1"/>',
    'logout': '<path d="M15 4h4v16h-4"/><path d="M12 8l-4 4 4 4M8 12h9"/>',
    'info': '<circle cx="12" cy="12" r="8"/><path d="M12 11v5m0-8v.5"/>',
    # 动作
    'search': '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    'plus': '<path d="M12 5v14m-7-7h14"/>',
    'copy': '<rect x="9" y="9" width="11" height="11" rx="2"/>'
            '<path d="M5 15V6a2 2 0 012-2h9"/>',
    'eye': '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/>'
           '<circle cx="12" cy="12" r="2.5"/>',
    'eye-off': '<path d="M3 3l18 18"/>'
               '<path d="M10.6 5.1A9.8 9.8 0 0112 5c6.5 0 10 6 10 6a17 17 0 01-3 3.6'
               'M6.6 6.6C4 8.2 2 12 2 12s3.5 6 10 6c1.4 0 2.7-.3 3.9-.8"/>',
    'edit': '<path d="M4 20h4L20 8l-4-4L4 16z"/>',
    'trash': '<path d="M4 7h16m-9-3h2m-6 3l1 13h8l1-13"/><path d="M10 11v6m4-6v6"/>',
    'refresh': '<path d="M20 12a8 8 0 11-2.3-5.6"/><path d="M20 4v5h-5"/>',
    # 领域
    'key': '<rect x="3" y="11" width="8" height="9" rx="2"/>'
           '<path d="M11 11l9-9m-4 1l3 3m-6 0l3 3"/>',
    'lock': '<rect x="7" y="11" width="10" height="9" rx="2"/>'
            '<path d="M10 11V8a2 2 0 014 0v3"/>',
    'folder': '<path d="M4 6a2 2 0 012-2h4l2 2h6a2 2 0 012 2v9a2 2 0 01-2 2H6a2 2 0 01-2-2z"/>',
    'star': '<path d="M12 4l2.4 5 5.6.8-4 4 1 5.6-5-2.7-5 2.7 1-5.6-4-4 5.6-.8z"/>',
    'link': '<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1.5 1.5"/>'
            '<path d="M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1.5-1.5"/>',
    'note': '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h6m-6 4h4"/>',
}


def icon_svg(name: str, color: str, stroke_width: float = 1.5) -> str:
    """图标名 + 颜色 → 完整 SVG 字符串。未知名抛 KeyError。"""
    try:
        body = _PATHS[name]
    except KeyError:
        raise KeyError(f'未知图标: {name!r}（可用: {sorted(_PATHS)}）') from None
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
            f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
            f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def available_icons() -> list:
    return sorted(_PATHS)


def to_pixmap(name: str, color: str, size: int = 18):
    """SVG → 透明底 QPixmap（运行时用；Qt 缺失时抛 ImportError）"""
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(QByteArray(icon_svg(name, color).encode('utf-8')))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)   # PySide6 的 render 需要 QPainter 而非 QPixmap 直传
    renderer.render(painter)
    painter.end()
    return pixmap


def to_icon(name: str, color: str, size: int = 20):
    """SVG → QIcon（to_pixmap 的便捷封装）"""
    from PySide6.QtGui import QIcon
    return QIcon(to_pixmap(name, color, size))
