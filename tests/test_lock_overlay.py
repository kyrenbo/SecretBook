"""锁屏遮罩状态机测试：进入/解锁/失败计次/升级强制注销/设置回环"""
from utils.lock_overlay import LockOverlayState, read_enabled_setting, write_enabled_setting


class TestEngage:
    def test_engage_sets_state(self):
        s = LockOverlayState()
        assert s.engage() is True
        assert s.engaged is True

    def test_engage_idempotent(self):
        s = LockOverlayState()
        s.engage()
        assert s.engage() is False   # 已锁定再锁返回 False
        assert s.engaged is True

    def test_engage_resets_counter(self):
        s = LockOverlayState()
        s.engage()
        s.attempt_unlock(False)
        assert s.engage() is False   # 幂等：重复 engage 不清计数
        assert s.failed_attempts == 1

    def test_disengage(self):
        s = LockOverlayState()
        s.engage()
        s.disengage()
        assert s.engaged is False
        assert s.failed_attempts == 0


class TestUnlock:
    def test_correct_password_unlocks(self):
        s = LockOverlayState()
        s.engage()
        unlocked, escalate = s.attempt_unlock(True)
        assert unlocked is True and escalate is False
        assert s.engaged is False

    def test_wrong_password_counts(self):
        s = LockOverlayState(max_attempts=3)
        s.engage()
        unlocked, escalate = s.attempt_unlock(False)
        assert unlocked is False and escalate is False
        assert s.remaining_attempts() == 2

    def test_escalates_at_max_attempts(self):
        s = LockOverlayState(max_attempts=3)
        s.engage()
        s.attempt_unlock(False)
        s.attempt_unlock(False)
        unlocked, escalate = s.attempt_unlock(False)
        assert unlocked is False and escalate is True
        assert s.engaged is False   # 升级时解除软锁（改走强制注销）

    def test_reengage_after_escalation(self):
        """升级注销后仍可再次手动锁定（新会话场景）"""
        s = LockOverlayState(max_attempts=1)
        s.engage()
        _, escalate = s.attempt_unlock(False)
        assert escalate is True
        assert s.engage() is True   # 计数已重置

    def test_unlock_when_not_engaged(self):
        """未锁定时尝试解锁视为无害成功（防御式）"""
        s = LockOverlayState()
        unlocked, escalate = s.attempt_unlock(False)
        assert unlocked is True and escalate is False


class TestSettings:
    def test_roundtrip_true(self):
        class FakeSettings(dict):
            def value(self, k, default=None):
                return self.get(k, default)

            def setValue(self, k, v):
                self[k] = v

        fs = FakeSettings()
        write_enabled_setting(fs, True)
        assert read_enabled_setting(fs) is True

    def test_roundtrip_false(self):
        class FakeSettings(dict):
            def value(self, k, default=None):
                return self.get(k, default)

            def setValue(self, k, v):
                self[k] = v

        fs = FakeSettings()
        write_enabled_setting(fs, False)
        assert read_enabled_setting(fs) is False

    def test_default_enabled_when_unset(self):
        class FakeSettings(dict):
            def value(self, k, default=None):
                return default

        assert read_enabled_setting(FakeSettings()) is True
