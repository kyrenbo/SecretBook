# AGENTS.md

供 AI 编码助手（Claude Code / Codex / Cursor / Qoder 等）了解本仓库约定。

## 项目速览

- **这是什么**：Python + PySide6 桌面密码管理器，**安全敏感项目**
- **测试**：`pytest tests/ -q`（72 个用例，全部不依赖 Qt——UI 代码用 py_compile + ruff 验证）
- **检查**：`ruff check .`
- **运行**：`python main.py`（需要 PySide6）

## 安全铁律（高于一切约定）

1. 口令哈希与加密密钥都走 `utils/crypto.py`（PBKDF2-600k + 独立随机盐 + Fernet 认证加密）。**禁止**引入任何弱化参数（降低迭代次数、复用盐、ECB 模式等）
2. 任何落盘数据必须是密文——新增持久化字段时先确认测试 `test_data_encrypted_at_rest` 覆盖
3. v1.0 的历史教训：加密密钥绝不能由用户名等公开信息派生
4. 改动 `utils/crypto.py` 或 `utils/data_manager.py` **必须**附带测试；涉及安全语义的加回归校验向量
5. v1.0 用户的数据迁移路径（`_migrate_user_v1_to_v2`）不可破坏——老用户升级零手动操作是硬承诺

## 代码约定

- 提交信息：中文，`feat:/fix:/docs:/style:` 前缀 + 空行 + 要点列表
- UI 层（`ui/`）不直接碰加密；数据层（`utils/`）不 import Qt
- 输出给用户看的一切文案用中文
- Python 3.9+ 兼容（类型注解用 `Optional[X]` 不用 `X | None`）

## 工作流

一切改动走分支 + PR（feat/fix/docs 前缀），不直接提交 main。CI：Ubuntu/Windows × Py3.9-3.13（3.9 仅 Windows）。

## 界面约定（SDS 工作台，2026-12 起）

- 主窗口为三栏工作台：图标轨（ui/icons.py 线性图标）| 单列列表（EntryListWidget）| 常驻详情（DetailPanelWidget）；健康仪表盘为独立页（HealthDashboardWidget）
- 颜色一律走 SDS 令牌（utils/design_tokens），禁止在 ui/ 写裸 hex——新组件色值运行时读 ThemeManager.current() 的令牌包
- emoji 图标已废弃；新图标先加进 ui/icons.py 注册表再使用
- 复制密码的动作必须发 clipboard_password_copied（剪贴板防护钩子）
- password_table.py 已退役（新列表为其信号契约的继承者），R3 删除
