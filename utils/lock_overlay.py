"""锁屏遮罩状态机：软锁定/解锁尝试/失败升级。

与空闲自动锁定（SessionGuard→force_lock 回登录页）互补：
遮罩是**手动即时遮挡**（Ctrl+L），隐藏全部库内容但保持会话；
解锁需重新验证主密码（复用 login_user 的 PBKDF2 校验）。
连续失败达上限升级为强制注销（防暴力试解锁）。

Qt 无关：剪贴板/窗口操作由调用方注入，纯逻辑可测。
"""

MAX_ATTEMPTS = 5          # 连续失败上限，达到即升级强制注销
SETTING_KEY = 'lock_overlay_enabled'   # QSettings 开关键（默认开启）


class LockOverlayState:
    """遮罩锁定状态机（Qt 无关）"""

    def __init__(self, max_attempts: int = MAX_ATTEMPTS):
        self.engaged = False
        self.failed_attempts = 0
        self.max_attempts = max(1, max_attempts)

    def engage(self) -> bool:
        """进入遮罩锁定（已锁定时幂等返回 False）"""
        if self.engaged:
            return False
        self.engaged = True
        self.failed_attempts = 0
        return True

    def disengage(self) -> None:
        """解除锁定（验证通过后调用）"""
        self.engaged = False
        self.failed_attempts = 0

    def attempt_unlock(self, password_ok: bool) -> tuple:
        """提交一次解锁尝试。

        Returns:
            (unlocked: bool, should_force_logout: bool)
            should_force_logout=True 表示失败次数达上限，应升级强制注销
        """
        if not self.engaged:
            return True, False   # 未锁定时尝试解锁视为无害成功
        if password_ok:
            self.disengage()
            return True, False
        self.failed_attempts += 1
        if self.failed_attempts >= self.max_attempts:
            self.disengage()
            return False, True   # 升级：回登录页
        return False, False

    def remaining_attempts(self) -> int:
        """剩余可尝试次数（达到 0 前最后一次失败即升级）"""
        return max(0, self.max_attempts - self.failed_attempts)


def read_enabled_setting(settings) -> bool:
    """从 QSettings 读开关（默认开启；settings 为 Qt QSettings，注入便于测试）"""
    return settings.value(SETTING_KEY, True) in (True, 'true', 'True', 1, '1')


def write_enabled_setting(settings, enabled: bool) -> None:
    """写开关"""
    settings.setValue(SETTING_KEY, bool(enabled))
