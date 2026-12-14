# Mac 上的 Codex Bark 通知

## 已经能收到 Bark 通知

1. 解压 0.2.4 更新包，双击 `update-macos.command`。也可以在解压目录的终端中运行 `/bin/zsh ./update-macos.command`。
2. 等待一条图标测试通知。在项目外启动时，测试标题一般会显示 `Codex`。
3. 在 Mac 的 Codex 侧栏选一个自定义过名称的项目，运行一条简单任务。核对 iPhone 通知第一行的项目名和第二行的状态。若系统要求重新确认 Hook，先核对通知器路径。

更新器会备份现有脚本，先自检再替换。它保留钥匙串、Codex 权限、现有 Hook 和其他通知器。若终端提示未发现交互提问 Hook，请按下面的完整安装步骤添加。更新器不会自动添加新的 Hook。

## 首次安装或补齐中途提问提醒

1. 在 Mac 双击 `install-macos.command`。
2. 等终端显示 `Paste Bark push URL (input hidden)`，再在 iPhone 的 Bark 中选择「服务器列表 → api.day.app → 复制地址和 Key」。只在隐藏输入框粘贴完整 HTTPS 地址，按回车。
3. 查看两条测试通知，完全退出并重启 Codex。核对并信任指向本机通知器的 `PermissionRequest` 和精确匹配 `request_user_input` 的 `PreToolUse`。
4. 如需手机回复或批准，用同一账号与工作区在 ChatGPT Remote 中连接这台 Mac。Bark 通知只负责打开 ChatGPT。

安装器会备份 Codex 配置并更新通知挂接。它不会修改审批策略、审查人或沙盒模式。

## 名称和图标

- **侧栏名称**　每次发送时，通知器会查询当前对话的桌面项目归属，并在必要时读取本机项目数据库和工作区标签。桌面端改名后，后续通知使用本机已保存的新名称。
- **隐私**　项目名会出现在 Bark 服务和 iPhone 锁屏上。发送内容不含对话标题、正文、命令和本地路径。明确无项目或归属冲突时只显示 `Codex`。
- **备用名称**　如果名称只存在于 ChatGPT 网页端，本程序无法直接同步。对于未匹配的本地项目，可双击 `extras/set-project-name.command`，选择项目文件夹并输入名称。映射保存在 `~/.codex/notifications/project-names.json`。桌面已识别的项目名称仍然优先。
- **Codex 图标**　新 iPhone 通过 HTTPS 加载本仓库的 Codex 图标，首次下载后由 Bark 缓存。如果新通知还显示默认图标，请让手机和 Mac 连接同一个可信 Wi-Fi，双击 `extras/cache-icon.command`。此时会临时开启本地 8765 端口，只提供图标文件。看到新测试通知的图标后输入 `y`，直接回车可保留原设置。该操作结束后本地服务关闭。

## 验证与恢复

下面的命令可在具体项目目录中运行。路径测试只检查目录匹配。真实任务还会检查对话对应的项目 ID。

```bash
/usr/bin/python3 ~/.codex/notifications/codex_bark.py check
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-project
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-input
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-approval
```

如需换手机地址，运行 `/usr/bin/python3 ~/.codex/notifications/codex_bark.py configure`。请勿将完整地址发到聊天、截图或 GitHub。

测试推送用于查看样式。中途提问依赖桌面端实际触发并信任相应 Hook。批准提醒仅在桌面日志明确识别为人工审核时触发，自动审查、Full Access 和未知审核状态保持静默。

更新器在终端显示旧脚本的完整备份位置。若需恢复，退出 Codex，将对应时间的 `~/.codex/backups/codex-bark-notifier-runtime/<时间>/codex_bark.py` 复制回 `~/.codex/notifications/`，再重新打开 Codex。完整安装的配置备份另存于 `~/.codex/backups/codex-bark-notifier/`。如设置了 `CODEX_HOME`，请将上述路径中的 `~/.codex` 替换为对应目录。
