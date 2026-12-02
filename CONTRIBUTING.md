# 贡献指南

感谢你考虑为 SecretBook 做出贡献！无论是报告 Bug、提出建议还是提交代码，都欢迎。

## 开发环境

```bash
# 克隆仓库
git clone https://github.com/kyrenbo/SecretBook.git
cd SecretBook

# 安装依赖（Python 3.9+）
pip install PySide6 cryptography
pip install pytest ruff  # 开发工具
```

## 开发流程

1. Fork 仓库并创建特性分支：`git checkout -b feat/my-feature`
2. 修改代码，确保以下检查全部通过：

```bash
# 运行测试（不需要安装 Qt，纯逻辑测试）
pytest

# 代码检查
ruff check .
```

3. 提交 Pull Request，描述清楚：改了什么、为什么、如何验证

## 约定

- 提交信息使用中文或英文均可，推荐格式：`类型: 摘要`，如 `fix: 修复搜索框清空后列表不刷新`
- 核心加密与数据层（`utils/`）的变更**必须附带测试**，涉及安全语义的请同时补充回归校验
- 请勿引入新的运行时依赖，除非在 Issue 中先行讨论
- 安全相关的修改请在描述中说明威胁模型与权衡

## 报告问题

- Bug 报告请附上：操作系统、Python 版本、复现步骤、期望与实际行为
- 安全漏洞请走 [SECURITY.md](SECURITY.md) 中的私密渠道，不要公开发布
