# Contributing

欢迎提交兼容性修复、文档改进和保守的通知逻辑改进。

## 开发检查

```bash
python3 scripts/build-release.py --mac-download
python3 tests/test_package.py
python3 scripts/build-release.py
```

插件结构还应使用 Codex `plugin-creator` 的 `validate_plugin.py` 检查。

Windows PowerShell 的行为变更必须在真实 Windows 10/11 与 Windows PowerShell 5.1 上验证；没有运行过时请明确标注为静态检查。

## 安全要求

- 不要提交真实 Bark URL、device key、Keychain/DPAPI 导出、日志或包含密钥的截图。
- 通知 Hook 必须 fail-open：Bark 失败不能阻塞 Codex。
- Hook 不得返回 allow/deny，不得降低 Codex 权限设置，也不得把审批接口暴露到公网。
- 对人工批准状态判断不确定时保持静默，避免误报。

提交前请确认 `git diff --check`、测试、JSON 解析和 Release ZIP 完整性检查均通过。
