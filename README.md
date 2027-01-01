# 🔐 SecretBook 密码本

<div align="center">

[![CI](https://github.com/kyrenbo/SecretBook/actions/workflows/ci.yml/badge.svg)](https://github.com/kyrenbo/SecretBook/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![License](https://img.shields.io/badge/License-Apache%202.0-green)
[![Tests](https://img.shields.io/badge/tests-362%20unit%20%2B%2085%20E2E-brightgreen)](https://github.com/kyrenbo/SecretBook/actions/workflows/ci.yml)

**一个简单、安全、易用的本地密码管理工具**

A simple, secure, and easy-to-use local password manager built with Python + PySide6.

[功能特性](#-功能特性) · [安全设计](#️-安全设计) · [快速开始](#-快速开始) · [English](#english)

</div>

---

## 📸 界面截图

| 登录界面 | 主界面 |
| :---: | :---: |
| ![登录界面](assets/login.png) | ![主界面](assets/main.png) |
| **添加密码** | |
| ![添加密码](assets/add.png) | |

## ✨ 功能特性

- 🎲 **密码生成器** - 密码学安全随机源，长度 8–64 可调，勾选的字符集保底出现；生成即显强度评级
- 🔐 **两步验证码（TOTP）** - 为条目绑定 Base32 密钥，详情页实时生成 6 位验证码带倒计时
- 👁️ **防肩窥模式** - Ctrl+Shift+H 一键模糊全窗口 3 秒
- 🧹 **剪贴板残留防护** - 复制密码记哈希（不存明文），启动检测残留 + 30 秒自动清空
- 🔒 **锁屏遮罩** - Ctrl+L 手动软锁定，解锁重验主密码，连错 5 次强制注销
- 📥 **KeePass 导入** - KeePass 2 / KeePassXC / 中文版 CSV 表头自动映射，重复跳过不覆盖
- 📊 **健康报告 + 统计卡片** - 强度分/弱密码/超龄提醒（超 90 天建议更换）/安全日志时间线
- 🔒 **本地加密存储** - 所有密码数据经认证加密后仅保存在本地，不联网、不上传
- 👤 **多用户支持** - 多个用户账户，数据完全隔离
- 🔍 **智能搜索** - 按网站、用户名、备注等字段快速过滤
- 📂 **分类管理** - 自定义分类，支持按分类筛选
- 👁️ **安全查看** - 密码默认隐藏，点击临时显示
- 📋 **一键复制** - 快速复制密码到剪贴板
- 📤 **加密备份** - 导出文件使用独立口令加密，可在任意设备恢复
- 📥 **CSV 导出** - 明文导出（OWASP 公式注入防护 + 三重确认强警告）
- 🎨 **现代界面** - 简洁美观，支持深色主题

## 🛡️ 安全设计

SecretBook 认真对待密码安全。v1.1 完成了全面安全加固（详见 [CHANGELOG](CHANGELOG.md)）：

```
登录口令 ──PBKDF2-SHA256(600k次, 独立随机盐)──▶ 口令哈希   （仅校验登录）
登录口令 ──PBKDF2-SHA256(600k次, 另一随机盐)───▶ Fernet密钥 （加密所有数据）
```

- **密钥派生自登录密码**：数据加密密钥经 PBKDF2-HMAC-SHA256（600,000 次迭代，OWASP 2023 建议值）从登录密码派生，每账号独立随机盐
- **认证加密**：数据使用 Fernet（AES-128-CBC + HMAC-SHA256）加密，篡改可被检测
- **口令哈希安全存储**：PBKDF2 + 独立盐 + 恒定时间比较，抗彩虹表与时序攻击
- **独立导出口令**：备份文件与账号密钥解耦，跨设备、跨账号均可凭口令恢复
- **原子写入**：配置文件写入防中断损坏，单条数据损坏不影响整体
- **自动迁移**：v1.0 用户首次登录自动升级加密方案，旧备份仍可导入

完整威胁模型与已知边界见 [SECURITY.md](SECURITY.md)。

## 🚀 快速开始

### 环境要求

- Python 3.9+

### 从源码运行

```bash
git clone https://github.com/kyrenbo/SecretBook.git
cd SecretBook
pip install PySide6 cryptography pyperclip
python main.py
```

`pyperclip` 只被 Web 版用到：不装也能运行桌面版，Web 版的「复制」按钮不可用，其余功能正常。

### Web 版（可选）

除桌面版外还有一个 Web 界面入口——本地服务 + Edge `--app` 独立窗口，与桌面版读写同一个加密库：

```bash
python main_web.py              # 需要 Microsoft Edge；未安装时打印入口地址，可用任意浏览器打开
python main_web.py --selftest   # 视觉验收：一次性临时数据目录 + 演示账户，不触碰真实密码库
```

- 仅监听 `127.0.0.1` 随机端口；每次启动生成会话令牌，同机其他进程与浏览器里的其他网页都调不动它的 API（设计详见 [SECURITY.md](SECURITY.md)）
- 功能与桌面版对齐：条目 / 安全总览 / 统计 / 安全日志 / 锁屏 / CSV 明文导出（三段式强警告）
- 快捷键：`Ctrl+K` 快速搜索、`Ctrl+L` 锁屏、`Esc` 关闭弹窗；10 分钟无操作自动锁屏（与桌面版默认值一致）

### 打包为可执行文件

```bash
pip install pyinstaller
python -m PyInstaller --onefile --icon=assets/app.ico --windowed main.py
```

命令会输出一大串日志，最后两行是 `Building EXE from EXE-00.toc completed successfully.` 和 `Build complete! The results are available in: ...\dist`。**这就是成功了。** 可执行文件是 `dist\main.exe`，可以直接拷到别的电脑上运行，不需要安装 Python。

打包过程会在仓库根目录留下一个 `main.spec`，在 `build\` 目录留下中间文件。这两个都可以删除，不影响 `dist\main.exe`。

### v1.0 老用户升级

直接运行新版并登录，程序会自动将你的数据迁移到新的加密方案，无需任何手动操作。

## 🧪 开发与测试

```bash
pip install pytest ruff
pytest                 # 单元测试，无需安装 Qt
pytest tests/e2e       # Web 版端到端用例，需 Playwright 与 Chromium
pytest tests/test_desktop_theme.py tests/test_desktop_dialogs.py   # 桌面 Qt 级用例，需 PySide6
ruff check .  # 代码检查
```

## 🗺️ 路线图

- [x] v1.1.0 安全加固（密钥派生、随机盐、认证加密、透明迁移）
- [x] v1.2.0 密码生成器 + 强度评估 + 空闲自动锁定
- [x] v1.3.0 安全主题：密码健康报告 + 剪贴板自动清空 + 历史版本回滚
- [x] v1.4.0 效率主题：表格排序 / 双击详情 / 系统托盘
- [x] v1.5.0 体验主题：深色主题 / CSV 明文导出（强警告）/ HIBP 泄露查询 / TOTP / 到期提醒
- [x] v1.6.0 安全主题：剪贴板残留防护 / KeePass CSV 导入 / 锁屏遮罩 / 防肩窥 / 安全日志 / 统计卡片
- [x] v1.8.0 设计系统与工作台：SDS 四层设计令牌（light/dark 即时切换）/ 界面重构 v2 三栏工作台 / 健康仪表盘页 / Ctrl+K 快速搜索 / 主题色硬编码清零（97 迁移 + 9 语义豁免）
- [x] v1.9.0 Web 对齐：Web 版与桌面版功能面拉平——统计卡片 / 锁屏遮罩 / CSV 明文导出（三段式强警告）；webui bridge 层测试从零到 16 项
- [x] v1.10.0 Web 对齐 × i18n × 安全检查：HIBP 泄露检查（k-匿名）/ i18n 查表翻译基建 + 登录页、菜单、详情、导出四个区域的埋点 / 运行时语言切换 UI（登录页下拉 + 设置菜单）/ 明文导出持久警示条
- [x] v1.11.0 质量复盘 × Web 对齐：Web 本地服务安全边界（会话令牌/Host+Origin/CSP）/ Playwright E2E 67 项 + 安全复现 / 桌面全局主题修复（自 SDS 起从未生效的根因）/ 对话框布局守口 / Web 空闲锁定与快捷键 / 生成器四类保底
- [x] v1.12.0 i18n en 补齐 × 兼容守口：CSV 导出三段式对话框、密码编辑与生成器对话框、统计对话框、工具栏、详情对话框动作接入翻译（en 表 40 → 89 条）/ Python 3.9 注解兼容守口（ast 静态扫描，变异验证）/ CSV 域守口扩展
- [ ] 多语言支持（i18n）——查表基建与运行时语言切换 UI 已落地；**英文翻译目前只覆盖一部分界面**。`ui/` 下 20 个界面文件中 13 个已接入（登录页、锁屏页、菜单、工具栏、统计、密码编辑与生成器、健康报告、CSV 导出警示、安全日志、详情、主窗口），其余 7 个在切到英文后仍显示中文：密码列表与密码表格、详情面板、健康仪表盘、快速搜索、系统托盘、导入导出、增删改的提示、图标工具的报错文字。未完成：其余 7 个界面文件接入翻译、更多语言

欢迎在 [Issues](https://github.com/kyrenbo/SecretBook/issues) 中提出建议。

## 🔄 版本历史

详见 [CHANGELOG.md](CHANGELOG.md)。

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 📄 许可证

本项目采用 [Apache License 2.0](LICENSE) 许可证。

## ⚠️ 免责声明

本软件仅供学习和个人使用。请确保定期备份您的密码数据（请妥善保管导出口令，遗失将无法恢复备份内容），开发者不对数据丢失承担责任。

---

<a id="english"></a>
## English

**SecretBook** is a simple, secure, and easy-to-use local password manager built with Python and PySide6.

### Highlights

- All data stored locally with authenticated encryption (Fernet / AES-128-CBC + HMAC-SHA256) — no network, no cloud
- Data encryption key derived from your login password via PBKDF2-HMAC-SHA256 (600,000 iterations, per-account random salt)
- Login password verified with a separate PBKDF2 hash (constant-time comparison)
- Encrypted backups protected by an independent export passphrase, restorable on any device
- Atomic writes prevent vault corruption; corrupted records are isolated instead of breaking the vault
- Seamless transparent migration from v1.0 on first login

### Quick Start

```bash
git clone https://github.com/kyrenbo/SecretBook.git
cd SecretBook
pip install PySide6 cryptography pyperclip
python main.py
```

Requires Python 3.9+. UI is primarily Simplified Chinese. Licensed under Apache-2.0 — see [SECURITY.md](SECURITY.md) for the full threat model.
