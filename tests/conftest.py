"""共享测试夹具"""
import sys
from pathlib import Path

import pytest

# 保证从任意目录运行 pytest 都能导入项目包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def fast_kdf(monkeypatch):
    """测试环境降低 PBKDF2 迭代次数（600k 用于真实安全，测试只需验证逻辑）"""
    from utils import crypto

    monkeypatch.setattr(crypto.CryptoManager, 'ITERATIONS', 1_000)
