# Implementation Notes

## Runtime contract

- Codex `notify` invokes the configured command and appends one JSON payload argument.
- `PermissionRequest` Hook sends JSON on stdin and must not return an approval decision.
- `PreToolUse` with the Mac matcher `^request_user_input(_async)?$` or Windows matcher `^request_user_input$` sends JSON on stdin before an interactive question card waits for the user.
- Bark failures are fail-open and never block Codex.
- Notification bodies redact URLs and obvious token/password assignments.
- Event deduplication uses available session/thread, turn, and tool identifiers.
- Notification copy is limited to the project label and one status phrase. Windows retains its original directory-based label.

## Completion and reply filter

- Legacy `notify` also receives internal `agent-turn-complete` events such as automatic thread-title generation.
- Before sending completion or reply-needed alerts, each runtime resolves the event's thread ID to the first `session_meta` record under the Codex `sessions` or `archived_sessions` directory.
- It sends only when the metadata ID matches and `thread_source=user`, the turn ID is present, and `last-assistant-message` is non-empty.
- Internal title generation has no persisted user session; guardian and spawned-agent sessions use `thread_source=subagent`. Both are silent.
- Missing, malformed, unknown, or future incompatible metadata fails closed without a Bark alert.
- Mid-turn reply reminders require a persisted user session. Mac users can also receive non-blocking `request_user_input_async` alerts. Both names must match exactly.
- The deduplication identity includes `tool_use_id`, allowing a later question card in the same turn to alert once without duplicating the same tool call.

## Manual approval filter

- A `PermissionRequest` event alone does not prove that a person must act; Codex auto-review can receive the same event.
- The runtime maps the Hook's session ID to the newest Codex Desktop log entry and reads both `resolvedApprovalPolicy` and `resolvedApprovalsReviewer`.
- `resolvedApprovalPolicy=never` (Full access), any non-`user` reviewer, or a missing reviewer fails closed without a Bark approval alert.
- It sends only for the exact value `user`.
- `auto_review`, `dontAsk`, `bypassPermissions`, missing logs, unknown reviewers, and parse failures are silent.
- The filter never returns an approval decision and never changes Codex's permission configuration.

## Windows

- Runtime: Windows PowerShell 5.1 (`powershell.exe`).
- Secret: DPAPI via `ConvertFrom-SecureString`, scoped to the current Windows user.
- Config and Hook JSON are written as UTF-8 without BOM for Codex parser compatibility.
- Paths: `%CODEX_HOME%` when defined, otherwise `%USERPROFILE%\.codex`.
- The installer backs up config and hooks, merges the permission hook, and captures a JSON-compatible existing `notify` array for best-effort forwarding.
- Reviewer lookup checks common user-scoped Codex Desktop log locations under `%LOCALAPPDATA%` and `%APPDATA%`; `CODEX_BARK_LOG_ROOT` can override the root for diagnostics.

## macOS

- Runtime: `/usr/bin/python3`.
- Secret: generic password in macOS Keychain.
- Paths: `$CODEX_HOME` when defined, otherwise `~/.codex`.
- Existing notify forwarding uses a protected JSON command-array file.
- Reviewer lookup uses `~/Library/Logs/com.openai.codex`; `CODEX_BARK_LOG_ROOT` can override the root for diagnostics.

### macOS project display names

The top-level active desktop state in `.codex-global-state.json` supplies `thread-project-assignments` and `local-projects`. The thread ID in a completion event and the session ID in a Hook follow the same lookup. With no active assignment, a read-only connection to `state_5.sqlite` under `CODEX_SQLITE_HOME` or `CODEX_HOME` checks the thread's project and project roots. Matching also considers workspace hints, named roots and legacy desktop labels. A local mapping can supply a missing name. Unassigned threads and ambiguous matches use `Codex`.

These are version-dependent local formats. No project state is written back. Do not include conversation titles, paths or prompts in Bark fields. Use `test-project` in a project directory for a path-based preview. Only a real turn has a thread assignment.

### Mac first run

The Finder launcher checks for Python 3.9 or newer and records the working interpreter in the generated commands. The installer uses local AppleScript dialogs with hidden input and a terminal fallback. An address is tested with one generic probe. The installer waits for both an explicit Bark success response and confirmation on the Mac. It then backs up existing files, writes the runtime and hooks with atomic replacements, and verifies a Keychain round trip. Secret data is sent to the macOS security utility through a pipe. An existing external notify array is saved locally for forwarding. Unsupported settings cause the installer to stop before editing.

## Icon caching

- The package includes `assets/codex-icon.png`.
- macOS uses the unchanged icon from the v0.2.2 asset over HTTPS. Bark caches this URL independently on each iPhone. No LAN service runs during a routine Mac update or install.
- The optional macOS cache helper temporarily serves only the icon on port 8765. The user confirms the new icon before the helper saves a LAN preference. Windows retains its original setup flow.

## Release build

- `scripts/build-release.py` uses explicit platform allowlists and creates separate macOS and Windows ZIPs under `dist/`.
- ZIPs exclude caches, bytecode, local state, keys, and the other platform's installer.
- The homepage links to the dedicated Mac archive. Rebuild with `python3 scripts/build-release.py --mac-download` before committing changes to packaged files. Tests compare extracted bytes to source, verify executable modes and simulate an install into an empty home.
