# Decision Log

## 2026-12-14 · Mac first run

- The homepage uses a small, version-controlled ZIP produced from an explicit allowlist. All installation code is inspectable, and the Mac does not download further scripts.
- The only device-specific input is the recipient’s own Bark address or default device key. Installation needs a test receipt confirmation. Hook trust stays with the user in Codex.
- Only exact question tool names qualify. Distinguish a question that permits continued work from a blocking question.

## 2026-12-14

- Prefer the current desktop thread assignment and sidebar label to folder heuristics. Use only read-only project metadata, with a generic Codex title if identification is uncertain.
- Use the bundled icon from a stable public HTTPS URL by default. An existing iPhone's local icon cache cannot be assumed to exist on another iPhone.
- Keep an update of the Mac notifier separate from the full setup that registers hooks. The updater can run without replacing the user's stored Bark URL.

## 2026-07-14

- Treat legacy completion events as untrusted until their thread ID resolves to persisted `session_meta` with `thread_source=user`.
- Suppress internal title generation, guardian, spawned-agent, missing-message, malformed, and unknown-source completion/reply events. Fail closed because a missed non-actionable alert is safer than a false completion alert.
- Keep approval filtering independent: only the positively resolved human reviewer (`user`) can trigger approval, while `auto_review`, Full access/bypass, and unknown states remain silent.
- Treat `request_user_input` as a separate actionable state from permission approval. Match it exactly through `PreToolUse`, label it as waiting for a reply, and keep unrelated tool calls silent.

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
