# macOS 安装说明

适用于 macOS 上已安装 Codex/ChatGPT 桌面 App、iPhone 上已安装 Bark 与 ChatGPT 的用户。整个过程通常只需要几分钟。

## 1. 下载并解压

1. 打开项目的 [Latest Release](https://github.com/Erica1029/codex-bark-notifier/releases/latest)。
2. 下载名称以 `Codex-Bark-Notifier-macOS-` 开头的最新 ZIP。
3. 双击 ZIP 解压。

不要从 Windows 包里复制脚本到 Mac；两个包的密钥保存方式不同。

## 2. 复制 Bark 推送 URL

1. 在 iPhone 打开 Bark。
2. 进入“服务器”页面。
3. 复制以 `https://` 开头的完整推送 URL。

这个 URL 包含你的设备 key。不要把它发到聊天、GitHub Issue、截图或日志。

## 3. 运行安装器

1. 在解压后的文件夹双击 `install-macos.command`。
2. 如果 macOS 阻止运行，右键该文件，选择“打开”，再确认一次。
3. 终端出现 `Paste Bark push URL (input hidden)` 后，粘贴 URL并按回车。输入不可见是正常的。
4. 安装器会把 URL 存入 macOS Keychain，并备份现有 Codex 配置。

也可以从终端运行：

```bash
./install-macos.command
```

## 4. 缓存 Codex 通知图标

1. 保持 iPhone 与 Mac 连接同一 Wi-Fi。
2. 安装器会短暂启动一个只提供 Codex 图标的本地服务。
3. 等待 Bark 收到“任务完成”和“需要批准”两条测试通知。
4. 确认通知显示 Codex 图标后，在 Mac 终端按回车；临时服务随即关闭。

如果图标没出现，可先完成安装，之后重新运行安装器再试。通知功能不依赖图标缓存。

## 5. 重启 Codex 并信任 Hook

1. 完全退出并重新打开 Codex/ChatGPT 桌面 App。
2. 首次出现 `PermissionRequest` 和 `PreToolUse` Hook 信任提示时，检查路径位于 `~/.codex/notifications/`，然后允许。
3. 安装器不会改动 Approve for me、Full access、sandbox 或 reviewer 设置。

## 6. 配对手机 Remote

1. 在 Mac 的 Codex/ChatGPT 侧栏选择 `Set up Remote`。
2. 在 ChatGPT 手机 App 使用相同账号和 workspace 完成配对。
3. 确认手机 Remote 能看到这台 Mac 的任务。

Bark 通知点击后只负责打开 ChatGPT；批准与回复在 ChatGPT Remote 中完成。

## 7. 检查与测试

```bash
/usr/bin/python3 ~/.codex/notifications/codex_bark.py check
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-complete
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-approval
/usr/bin/python3 ~/.codex/notifications/codex_bark.py test-input
```

- `test-complete` 应使用 `paymentsuccess`。
- `test-approval` 应使用 `healthnotification`。
- `test-input` 应使用 `healthnotification`。
- 测试批准通知不代表 Codex 当前真的需要人工批准。

## 常见问题

### 收到完成通知，但没有批准通知

这是预期行为。Approve for me、Full access、自动审查或无法确认 reviewer 时都不会推送批准提醒。只有 Codex 真正在电脑上停下来等待人工点击时才提醒。

### 新建聊天不应立即收到“已完成”

0.2.2 起只对 `thread_source=user` 的真实任务推送完成或等待回复通知。内部聊天标题生成、guardian 和子代理回合会保持静默。

### Codex 出现选项问题，Bark 没有提醒

0.2.3 起通过 `PreToolUse` 精确捕获 `request_user_input`。确认已重启 Codex 并信任该 Hook；这类通知文案是“等待回复”，不是“需要批准”。

### 点击通知只打开 ChatGPT 首页

当前没有公开且稳定的单任务 Remote 深链。进入 ChatGPT 后点 `Remote` 查看对应任务。

### Bark 没有声音

到 iOS“设置 → 通知 → Bark”，开启声音与时效性通知，并检查手机未将 Bark 静音。

### 想恢复安装前配置

备份位于 `~/.codex/backups/codex-bark-notifier/`。关闭 Codex 后，用最近时间目录里的 `config.toml` 和 `hooks.json` 恢复，再重启 Codex。
