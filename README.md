# Codex Bark Notifier

**Mac 上的 Codex 完成任务、提出问题或等待你批准时，iPhone 会收到 Bark 提醒。**

[**下载 Mac 安装包 ↓**](https://github.com/Erica1029/codex-bark-notifier/raw/refs/heads/main/downloads/Codex-Bark-Mac.zip)　·　[**iPhone 安装 Bark**](https://apps.apple.com/app/bark-custom-notifications/id1403753865)　·　[完整教程与排错](docs/INSTALL-macOS.md)

Mac 版 **0.3.0**　｜　适用于本机运行的 Codex 和 iOS 15 及以上设备。只接收提醒时，手机装 Bark 即可。无需 OpenAI API Key、GitHub 账号或自建服务器。

## 第一次安装

| 步骤 | 在哪里 | 操作 |
| --- | --- | --- |
| 1 | iPhone | 打开 [Bark](https://apps.apple.com/app/bark-custom-notifications/id1403753865)，允许通知。在首页点 **发送测试**，确认能收到。 |
| 2 | Mac | 先登录并运行一次 Codex。下载上方 ZIP，完整解压，双击 **`install-macos.command`**。 |
| 3 | iPhone → Mac | **等 Mac 弹出输入框再复制。** 在 Bark 点 **服务器列表 → api.day.app → 复制地址和 Key**。回到 Mac，按 **⌘V** 粘贴并点 **发送测试**。 |
| 4 | Mac | iPhone 收到 **Codex · 连接测试** 后，点 **收到并安装**。安装器自动备份和更新配置，将地址存入 Mac 钥匙串。 |
| 5 | Codex | 用 **⌘Q** 完全退出再打开。进入 **Settings → Hooks** 或点输入框里的 **Review hooks**。核对下方两项，按提示信任。 |

若没有跨设备剪贴板，在 Mac 输入框里手动输入 `api.day.app` 下方那串设备 Key 即可，注意大小写。**只填自己的 Bark 地址或 Key，不要把它发给别人。**

如果 macOS 拦截首次打开，请查看 [Apple 的打开指引](https://support.apple.com/zh-cn/102445)。如果缺少 Python 3.9 或更新版本，可按安装提示安装 Apple 命令行工具，再双击一次安装器。

### 只需要核对这两个 Hook

两条命令都应指向你自己 Mac 上的 `~/.codex/notifications/codex_bark.py`。如果自定义过 `CODEX_HOME`，请核对实际目录。

| Codex 里显示的事件 | 命令末尾 | 提醒内容 |
| --- | --- | --- |
| `PreToolUse` | `input-request` | 同步问题显示「等待回复」，异步问题显示「有新问题」 |
| `PermissionRequest` | `permission-request` | 需要本人手动确认时显示「需要批准」 |

### 确认已经装好

在 Mac 的 Codex 里**选一个本地项目**，发一句「请只回复 OK」。等本轮结束，iPhone 上应看到 Codex 图标、项目显示名和「✅ 已完成」。

手机收到「连接测试」说明 Bark 通道可用。收到这条真实任务通知，才说明本机 Codex 已接通。提问和批准提醒还依赖相应的 Hook 已受信任。

## 常见问题

- **下载链接打不开**　用 [GitHub 源码 ZIP](https://github.com/Erica1029/codex-bark-notifier/archive/refs/heads/main.zip) 备用，解压后同样双击 `install-macos.command`。首次安装请用本页的链接，Release 页面可能仍显示早期版本。
- **输入失败**　请用「复制地址和 Key」。首页示例的整条 `curl` 命令无法直接填写。地址输错可重试。
- **只有完成通知**　检查两个 Hook 的信任状态。提问提醒需要 Codex 实际发出受支持的提问事件。自动审批、Full Access 或无法确认由人审批的情况会跳过批准提醒。
- **想直接在手机上回复**　Bark 负责推送。可选用 ChatGPT App 的 Remote 连接同一台在线的 Mac，再回复或批准。
- **想换手机、换项目名或卸载**　见 [完整 macOS 指南](docs/INSTALL-macOS.md)。

## 隐私与适用范围

Bark 会收到通知标题、简短状态、图标和打开 ChatGPT 的链接。正式提醒的标题优先使用 Codex 桌面端的项目名，无法识别时使用 `Codex`。请留意项目名称可能出现在锁屏上。通知器不会把对话正文、工具参数或文件路径作为推送内容。

连接只针对安装了本工具的 Mac 上发出的事件。Mac 需保持开机和联网。ChatGPT 网页聊天和其他电脑上的任务不自动接入。安装器保留原有审批策略、审核人、沙盒设置和其他 Hook。已有外部 `notify` 命令会继续接收原始 Codex 事件。

## 其他入口

[Windows 安装说明](docs/INSTALL-Windows.md) · [技术实现](docs/Implementation-Notes.md) · [变更记录](CHANGELOG.md) · [测试与贡献](CONTRIBUTING.md) · [安全说明](SECURITY.md)

此项目由社区维护，与 OpenAI 和 Bark 均无官方隶属关系。感谢 [Finb/Bark](https://github.com/Finb/Bark)。代码采用 [MIT License](LICENSE)，Codex 图标及品牌权利另见 [NOTICE](NOTICE.md)。
