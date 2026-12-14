# Mac 与 iPhone 安装指南

[下载 Mac 安装包](https://github.com/Erica1029/codex-bark-notifier/raw/refs/heads/main/downloads/Codex-Bark-Mac.zip) · [安装 Bark](https://apps.apple.com/app/bark-custom-notifications/id1403753865) · [返回首页](../README.md)

## 1　先准备手机和电脑

- 在 Mac 上打开并登录 Codex 桌面端。选择一个本地项目，确认能完成任务。安装前建议退出 Codex，避免它同时保存配置。
- iPhone 安装 [Bark - Custom Notifications](https://apps.apple.com/app/bark-custom-notifications/id1403753865)，首次打开时允许通知。Bark 首页应显示「通知权限已开启」。如果错过了提示，在「设置 → 通知 → Bark」开启允许通知、锁屏和横幅，按需打开声音和时效性通知。
- 在 Bark 首页点「发送测试」。若本机测试未收到，先检查网络、专注模式及系统通知权限，再连接 Mac。

## 2　打开安装器

在 Mac 下载 ZIP，双击解压。打开 `Codex-Bark-Mac` 文件夹，双击 **`install-macos.command`**。保留整个文件夹结构，安装器会用到 `plugins` 中的文件。正常情况下会先看到终端，再看到「Codex Bark · 连接 iPhone」窗口。

| 遇到的情况 | 怎么处理 |
| --- | --- |
| macOS 无法验证开发者 | 本项目使用未签名脚本。先确认文件来自本仓库并核对内容。确认可信后，尝试打开一次，再到「系统设置 → 隐私与安全性」中找到此文件并选择「仍要打开」。若系统明确报告恶意软件，停止操作。[Apple 说明](https://support.apple.com/zh-cn/102445) |
| 缺少 Python | 安装器会查找可用的 Python 3.9 或更新版本。选择「打开安装提示」，按 Apple 的提示安装命令行工具，完成后重新双击。无需完整 Xcode。[Apple 说明](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools) |
| 双击显示文本或缺少执行权限 | 从本页重新下载 ZIP，使用 Mac 自带的归档实用工具解压。确认来源后也可在解压目录运行 `/bin/zsh ./install-macos.command`。 |
| 没有弹窗但终端在等待 | 在终端的隐藏输入提示处粘贴，按回车。输入时不会显示字符。 |

## 3　粘贴自己的 Bark 地址

1. 等 Mac 弹出输入框。回到 iPhone，打开 Bark 底部的「服务器」。
2. 点击「服务器列表」，再点 `api.day.app` 所在的行，选择第一项 **「复制地址和 Key」**。
3. 如果两台设备能共享剪贴板，在 Mac 输入框按 **⌘V**。粘贴后内容会隐藏。没有共享剪贴板时，可照着手机上服务器名称下面那串字符输入设备 Key，保留大小写。
4. 点击「发送测试」。看到手机上的 **Codex · 连接测试** 后，再点 **收到并安装**。没收到时可选择「重新输入」或「取消」。确认前不会更改本机 Codex 配置。
5. 如果系统询问是否允许访问钥匙串，请核对本工具的服务名 `codex-bark-notifier`。安装结束后可删除下载的 ZIP 和解压目录。

**只需一项。** 默认服务器可填写完整地址或单独的设备 Key。自建服务器请填 HTTPS 地址，形式为 `https://你的服务器/设备Key`。不要复制首页整段 curl 命令。无需 OpenAI API Key、ChatGPT 密码或 GitHub 凭据。不要将设备 Key 发到聊天、截图或 Issue。

## 4　重启 Codex 并检查 Hook

用 **⌘Q** 完全退出并重新打开 Codex。点击输入框附近的 **Review hooks** 或进入 **Settings → Hooks**。查看两条命令的路径，再信任它们。使用 CLI 时，可在 Codex 的交互界面输入 `/hooks`。[Codex 官方文档](https://learn.chatgpt.com/docs/hooks)

| 事件 | 脚本参数 | 用途 |
| --- | --- | --- |
| `PreToolUse` | `input-request` | 精确匹配 `request_user_input` 和 `request_user_input_async` |
| `PermissionRequest` | `permission-request` | 仅当桌面日志能确认是人工审批时提醒 |

脚本应位于 `~/.codex/notifications/codex_bark.py`。自定义了 `CODEX_HOME` 时，以实际位置为准。信任提醒脚本不会自动同意 Codex 请求的操作。若公司或学校的设备策略限制 Hook，请联系管理员。

## 5　检验三类通知

| 要验证什么 | 在 Mac 本地 Codex 中怎么做 | iPhone 预期结果 |
| --- | --- | --- |
| 任务完成 | 在有名字的项目中发「请只回复 OK」 | 项目名和「✅ 已完成」 |
| 需要回答问题 | 在支持问题卡的模式中让 Codex 先通过选择题询问你的偏好 | 出现相应工具事件时收到「💬 等待回复」或「💬 有新问题」 |
| 人工审批 | 在正常使用中等待一次确实需要你点击的审批 | 能确认人工审核时收到「⚠️ 需要批准」 |

安装器的测试只验证 Bark 通道。任务名称以桌面侧栏中当前对话所属的项目为准。普通文字提问可能在本轮结束时被识别，客户端未产生对应事件的提问无法保证即时提醒。自动审批和 Full Access 下跳过批准提醒，保留原权限设置即可。

## 常见问题

**连接测试收到，但实际任务没提醒**

确认任务在已安装的 Mac 本地运行，Codex 已重启。尝试新建一个有项目归属的聊天，完成一轮有文字回复的任务。标题生成、子代理、没有最终消息、无法确认是用户任务的回合会被跳过。若仅问题卡没通知，优先检查两个 Hook 是否被信任。

**图标、标题或声音不对**

- 新手机首次通过 HTTPS 获取本仓库的 Codex 图标。[Bark 图标说明](https://github.com/Finb/Bark/blob/master/docs/params.md#icon)。若仍显示默认图标，让两台设备连同一个可信 Wi-Fi，运行 `extras/cache-icon.command`。看到图标后输入 `y`。该步骤临时在 8765 端口提供图标，确认或取消后服务关闭。
- 无法匹配侧栏名称时显示 `Codex`。仅网页端存在的项目名不会自动同步。对于未匹配的本地项目，可运行 `extras/set-project-name.command` 选择文件夹并设置备用名。它不会覆盖已识别的名字，也不会为明确无项目或归属冲突的会话强行匹配。
- 检查 iPhone 静音、专注模式，以及「设置 → 通知 → Bark」中的声音与时效性通知。普通提醒和提问提醒使用不同铃声。

**想在手机上回复或批准**

只收提醒时无需安装 ChatGPT 手机端。要在手机上操作，可另外使用同一账号和工作区登录 ChatGPT 手机 App，按桌面端的 Remote 配对提示连接 Mac。点击通知会尝试打开 ChatGPT，进入 Remote 查找相应任务。

**换手机或更换地址**

重新运行安装器，用新手机复制的地址完成收件测试。重复安装会更新本工具的 Hook，不会叠加相同的处理器。切勿将自己的地址发给其他使用者。

**恢复或卸载**

安装前会把原有文件备份在 `~/.codex/backups/codex-bark-notifier/<时间>/`，实际路径会出现在终端里。先退出 Codex。若此后没有其他配置变化，可以用此次备份恢复原有的 `config.toml` 和 `hooks.json`。新安装时若原文件不存在，对应备份也不会存在。

需要保留之后的修改时，只移除顶层指向 `codex_bark.py` 的 `notify`，从 `hooks.json` 中移除本工具的两条命令，保留其他 Hook。如果以前装过其他通知器，按备份恢复原来的 `notify`。可使用「钥匙串访问」删除 `codex-bark-notifier` 的 `push-url` 项。仅删除本工具创建的脚本和图标，请保留其他 Codex 文件。

## 数据流

Mac 在本机读取项目归属，向 Bark 服务器发送项目显示名、状态、铃声、图标地址及打开 ChatGPT 的链接。请考虑项目名对服务器和锁屏可见的影响。本工具使用普通 HTTPS 推送，未配置 Bark 端到端加密。Bark 地址由 Mac 钥匙串保管。若原本配置了其他通知程序，它将继续接收原始事件。
