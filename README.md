# Codex Bark Notifier

把 Codex 的任务状态通过 Bark 推送到 iPhone。通知只显示项目名和状态；点击后打开 ChatGPT App，真正的回复或人工批准仍在 ChatGPT `Remote` 完成。

[![Tests](https://github.com/Erica1029/codex-bark-notifier/actions/workflows/test.yml/badge.svg)](https://github.com/Erica1029/codex-bark-notifier/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/Erica1029/codex-bark-notifier)](https://github.com/Erica1029/codex-bark-notifier/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Mac 已安装用户

用本分支的 0.2.4 更新包，解压后双击 `update-macos.command`。它会备份旧脚本、保留已保存的 Bark 地址和现有 Hook，并发送一条图标测试。如果终端提示缺少中途提问 Hook，请按 [macOS 说明](docs/INSTALL-macOS.md) 完成安装。GitHub 的 Latest Release 可能仍是较早版本。

Mac 通知第一行显示当前对话所属的桌面项目名，第二行显示状态。未识别到名称的通知使用 `Codex`。在项目外运行的测试也可能显示 `Codex`。请用真实项目中的一轮任务检查标题。

## 先准备好

- iPhone：安装 Bark 与 ChatGPT，并允许 Bark 的横幅、声音和时效性通知。
- 电脑：已安装并登录 Codex/ChatGPT 桌面 App。
- Bark：在 App 的“服务器”页面复制完整推送 URL；只粘贴到安装器的隐藏输入框，不要发到聊天、Issue 或截图里。

使用当前分支的源码压缩包，或在 [Releases](https://github.com/Erica1029/codex-bark-notifier/releases/latest) 选择已经发布的版本。详细步骤见 [macOS 安装说明](docs/INSTALL-macOS.md) 或 [Windows 安装说明](docs/INSTALL-Windows.md)。

## 通知效果

下表展示 macOS 的通知正文。Windows 保持原有的项目名与状态合并格式。

| 场景 | 文案 | 铃声 | 何时发送 |
| --- | --- | --- | --- |
| 任务完成 | `✅ 已完成` | `paymentsuccess` | 真实用户任务的一轮已结束 |
| 等待回复 | `💬 等待回复` | `healthnotification` | Codex 显示 `request_user_input` 交互问题 |
| 人工批准 | `⚠️ 需要批准` | `healthnotification` | 当前任务明确由人工 reviewer 审批 |

批准通知严格服从 Codex 当前任务的权限设置：

- `Approve for me` / `auto_review`：不发送批准通知。
- `Full access` / bypass：不发送批准通知。
- Codex 没有在电脑上停下来等你点批准：不发送批准通知。
- 只有当前任务明确使用人工 reviewer (`user`) 时才发送。
- 无法确认 reviewer 时也保持静默，避免误报。

安装器不会修改 `approval_policy`、`approvals_reviewer` 或 `sandbox_mode`。

完成通知只处理 Codex 持久化任务中 `thread_source=user` 的最终回合。等待回复通知使用精确匹配 `request_user_input` 的 `PreToolUse` Hook，在交互问题卡出现时立即发送。两条路径都要求真实用户任务；标题生成、guardian、子代理和无法确认来源的事件保持静默。

## Windows 最快安装

前提：Windows 10/11 已安装并登录 Codex/ChatGPT 桌面 App，iPhone 已安装 Bark 和 ChatGPT。

1. 下载并解压名称以 `Codex-Bark-Notifier-Windows-` 开头的最新 ZIP。
2. 双击 `install-windows.cmd`。
3. 在隐藏输入框粘贴完整 Bark 推送 URL。不要把 URL 发到聊天。
4. 允许 Windows 防火墙的“专用网络”访问，仅用于首次缓存 Codex 图标。
5. 收到两条测试通知后按回车，重启 Codex。
6. Codex 首次提示 `PermissionRequest` 和 `PreToolUse` Hook 信任时确认允许。

完整说明与排错：[docs/INSTALL-Windows.md](docs/INSTALL-Windows.md)

Windows 使用当前用户的 DPAPI 加密保存 Bark URL，并在修改前备份 Codex 配置。

## macOS 最快安装

1. 下载并解压名称以 `Codex-Bark-Notifier-macOS-` 开头的最新 ZIP。
2. 双击 `install-macos.command`；若 macOS 阻止，右键选择“打开”。
3. 在终端的隐藏输入提示中粘贴 Bark URL。
4. 查看两条测试通知。iPhone 默认通过 HTTPS 获取 Codex 图标。
5. 重启 Codex，并确认首次 `PermissionRequest` 和 `PreToolUse` Hook 信任。

也可以在终端运行：

```bash
./install-macos.command
```

macOS 使用系统 Keychain 保存 Bark URL，并在修改前备份 Codex 配置。

完整说明与排错：[docs/INSTALL-macOS.md](docs/INSTALL-macOS.md)

## 手机 Remote

Bark 不能直接批准 Codex 操作。在电脑 ChatGPT/Codex 侧栏选择 `Set up Remote`，用相同账号与 workspace 的 ChatGPT 手机 App 完成配对。之后点击 Bark 通知会通过 `chatgpt://` 打开 ChatGPT，再进入 `Remote` 回复或批准。

手机 Remote 需要电脑开机、联网并保持 Codex/ChatGPT 运行。Bark 只负责提醒；它不会替你批准，也不会把电脑的审批接口暴露到公网。

## 检查与测试

macOS：

```bash
/usr/bin/python3 ~/.codex/notifications/codex_bark.py check
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-complete
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-approval
```

Windows PowerShell：

```powershell
powershell.exe -NoProfile -File "$HOME\.codex\notifications\codex_bark.ps1" check
powershell.exe -NoProfile -File "$HOME\.codex\notifications\codex_bark.ps1" test-complete
powershell.exe -NoProfile -File "$HOME\.codex\notifications\codex_bark.ps1" test-approval
```

直接运行 `test-approval` 只测试 Bark 铃声和显示，不代表当前 Codex 任务需要人工批准。

## 可选：作为本地 Codex 插件导入

在源码仓库根目录运行：

```text
codex plugin marketplace add <本文件夹完整路径>
codex plugin add codex-bark-notifier@codex-bark-portable
```

插件 Skill 会识别系统并引导运行对应安装器。插件安装本身不会读取 Bark URL，也不会绕过首次 Hook 信任。

## 更新或重装

Mac 已安装用户可以先运行 `update-macos.command`。需要重新配置地址和注册 Hook 时，再运行完整安装器。安装器会先把现有 `config.toml` 和 `hooks.json` 备份到 `~/.codex/backups/codex-bark-notifier/`，再更新通知程序；现有 Codex 权限模式保持不变。

## 卸载

1. 关闭 Codex。
2. 从 `~/.codex/config.toml` 删除指向 `codex_bark.py` 或 `codex_bark.ps1` 的顶层 `notify`。
3. 从 `~/.codex/hooks.json` 删除 Codex Bark Notifier 的 `PermissionRequest` handler，以及匹配 `request_user_input` 的 `PreToolUse` handler。
4. 如需恢复原配置，使用 `~/.codex/backups/codex-bark-notifier/` 中最近一次安装前的备份。
5. 可选：删除 `~/.codex/notifications/` 中本项目文件，并重启 Codex。

不确定 JSON/TOML 编辑时，请优先恢复备份，不要删除整个 `.codex` 文件夹。

## 安全与隐私

- Bark URL 不写入仓库、`config.toml`、`hooks.json` 或日志。
- Windows 密钥只能由保存它的 Windows 用户在该电脑解密；macOS 使用 Keychain。
- 安装前备份保存在 `~/.codex/backups/codex-bark-notifier/`。
- Bark 请求失败不会阻塞 Codex，也不会自动批准或拒绝任何操作。
- 发现安全问题请先阅读 [SECURITY.md](SECURITY.md)，不要把 Bark key 发到公开 Issue。

## 已知边界

- Codex 当前公开 Hook 输入不包含最终 reviewer 结果。因此本项目用 Codex Desktop 本机日志中的当前任务 reviewer 做保守识别；如果桌面日志位置或格式变化，批准提醒会被静默抑制，而不会误报。
- 交互回复提醒依赖 Codex 将内置 `request_user_input` 工具交给 `PreToolUse` Hook。若未信任该 Hook，或未来工具名称变化，会保持静默。
- Codex 旧式 `notify` 事件不直接标注内部生成类型。本项目通过持久化 session 中的 `thread_source=user` 确认真实用户任务；未知或不兼容的来源会静默，不会猜测推送。
- macOS 0.2.4 已用模拟事件和本地测试端点验证。新版的锁屏显示和手机收件仍需实机确认。Windows 脚本保留 0.2.3 行为。
- 官方未公开直接进入某个 Remote 待审批任务的深链，因此通知只打开 ChatGPT App。
- macOS 默认通过 HTTPS 获取图标。Windows 安装和 Mac 可选的本地缓存模式需要同一 Wi-Fi。

## 开源声明

本项目为非官方社区工具，与 OpenAI 无隶属或背书关系。Codex、ChatGPT 名称及随包提供的 Codex 图标属于其各自权利人；图标不包含在 MIT 授权范围内。详见 [NOTICE.md](NOTICE.md) 和 [OpenAI Brand Guidelines](https://openai.com/brand/)。

## 致谢

感谢 [Finb](https://github.com/Finb) 及所有贡献者创建和维护 [Bark](https://github.com/Finb/Bark)。本项目使用 Bark 文档公开的推送接口，为 Codex 补充一键配置、任务状态识别和跨平台通知脚本。

本项目没有修改、复制或重新分发 Bark 的源码，因此准确的表述是“与 Bark 集成”，而不是“基于 Bark 源码修改”。Bark 采用 MIT License，并由其原作者和贡献者独立维护；本项目与 Bark 项目及维护者没有隶属或背书关系。

源码使用 [MIT License](LICENSE)。

欢迎贡献前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。
