"""系统托盘行为判定（纯逻辑，无 Qt 依赖——便于单元测试）。

约定：
- 托盘最小化默认关闭；开启后点关闭 = 隐藏到托盘而非退出
- 真正退出走托盘菜单的「退出」项，不经过 closeEvent 拦截
"""

MINIMIZE_SETTING_KEY = 'minimize_to_tray'
DEFAULT_MINIMIZE = False


def should_minimize_to_tray(close_requested: bool,
                            setting_enabled: bool) -> bool:
    """点击窗口关闭时，判断应最小化到托盘还是真正退出。

    Args:
        close_requested: 用户是否请求关闭窗口
        setting_enabled: 「最小化到托盘」设置是否开启

    Returns:
        True = 隐藏窗口到托盘；False = 真正关闭
    """
    return close_requested and setting_enabled


def read_minimize_setting(settings) -> bool:
    """从 QSettings 读取开关（兼容历史值：'true'/'1'/True/1 均视为开启）"""
    raw = settings.value(MINIMIZE_SETTING_KEY, DEFAULT_MINIMIZE)
    if isinstance(raw, bool):
        return raw
    return str(raw).lower() in ('true', '1', 'yes', 'on')
