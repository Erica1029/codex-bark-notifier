# Decision Log

## 2026-07-13

- Use a portable local Codex marketplace plus standalone installers; plugin installation alone cannot set the user-level `notify` key.
- Use Windows PowerShell 5.1 and DPAPI so the Windows path has no Python or third-party dependency.
- Use macOS Python 3 and Keychain because they match the verified local implementation.
- Preserve all of the user's task-level permission, reviewer, and sandbox settings; installers must not force manual approval or Full access.
- Use Bark for notification and ChatGPT mobile Remote for replies and approvals.
- Use `chatgpt://` because it was verified on the target iPhone; do not invent an undocumented Remote task deep link.
- Send approval alerts only when the current task is positively identified as using the human reviewer (`user`). Treat `auto_review`, Full access/bypass, and unknown state as silent.
- Use a conservative Codex Desktop log lookup because the documented `PermissionRequest` input does not expose the final reviewer. Fail closed: a missing/changed log may suppress an alert but must not create false approval alerts.
- Keep notification copy to project-directory name plus status so it is fully visible on the lock screen.
