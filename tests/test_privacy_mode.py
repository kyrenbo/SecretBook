"""防肩窥状态机测试（注入时钟，零睡眠零 Qt）"""
import pytest

from utils.privacy_mode import PrivacyModeState


class TestPrivacyMode:
    def test_activate_and_expire(self):
        pm = PrivacyModeState(duration_sec=3)
        pm.activate(now=1000)
        assert pm.is_active(now=1001) is True
        assert pm.is_active(now=1002.9) is True
        assert pm.is_active(now=1003.1) is False   # 到期自动复位
        assert pm.is_active(now=1004) is False

    def test_remaining_sec(self):
        pm = PrivacyModeState(duration_sec=3)
        pm.activate(now=1000)
        assert pm.remaining_sec(now=1001) == pytest.approx(2.0)
        assert pm.remaining_sec(now=1003.5) == 0.0

    def test_manual_deactivate(self):
        pm = PrivacyModeState(duration_sec=3)
        pm.activate(now=1000)
        pm.deactivate()
        assert pm.is_active(now=1000.5) is False

    def test_reactivate_after_expire(self):
        pm = PrivacyModeState(duration_sec=3)
        pm.activate(now=1000)
        assert pm.is_active(now=1004) is False
        pm.activate(now=2000)
        assert pm.is_active(now=2001) is True

    def test_duration_floor(self):
        """时长下限 0.5 秒（防误设 0 导致看不见恢复）"""
        pm = PrivacyModeState(duration_sec=0.01)
        pm.activate(now=1000)
        assert pm.is_active(now=1000.2) is True   # 0.5s 下限生效

    def test_never_activated(self):
        pm = PrivacyModeState()
        assert pm.is_active() is False
        assert pm.remaining_sec() == 0.0
