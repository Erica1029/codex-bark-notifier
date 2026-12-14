# Project Log

## 2026-12-14 · Mac first run

- Implemented macOS 0.3.0 with a Finder launcher, native address and confirmation dialogs, a text fallback, guarded configuration edits and a dedicated Mac archive.
- Validated extraction, an empty Codex home, existing settings, repeated installation, cancellation, delivery failure, Keychain failure, hook matching and project-title behavior with isolated fixtures. Actual delivery to a particular iPhone must be confirmed on that device.
- Added hosted Mac checks for compiling the AppleScript dialogs and exercising the Keychain commands using a temporary keychain and a synthetic value.

## 2026-12-14

- Built the macOS 0.2.4 update on the 0.2.3 question-handler branch. Included the in-place updater, automatic project titles, optional local fallback labels, and HTTPS delivery of the existing icon.
- Checked project matching, mock notification payloads, updater backups, missing hooks, plugin metadata and distribution ZIPs in a Linux environment. Device delivery, macOS Keychain access and iOS presentation still require an on-device check.

## 2026-07-14

- Traced the missing Bark alert for a visible Codex question card to an uncovered `request_user_input` tool call; this is distinct from `PermissionRequest` and the legacy completion notifier.
- Added an exact `PreToolUse` matcher for `request_user_input` on macOS and Windows, with user-task filtering and per-tool-call deduplication. Automatic permission review and unrelated tools remain silent.
- Backed up the existing macOS Hooks/runtime, installed the 0.2.3 runtime, merged the new Hook without changing Codex permission settings or existing Moshi Hooks, and trusted only the new exact Bark Hook.
- Verified the complete macOS path with a real Codex multiple-choice question card: the trusted Hook ran, Bark accepted the request, and a new `input` event was persisted. The test task was then interrupted without modifying project files.
- Passed the 12-check package suite, JSON parsing, Python compilation, diff validation, and a synthetic end-to-end Bark delivery test. Windows behavior remains statically and contract tested pending real Windows acceptance.
- Traced a false completion alert to Codex's internal `thread_title` generation, which emits the same legacy `agent-turn-complete` event family as a user task.
- Added a cross-platform completion/reply filter that requires persisted session metadata with a matching thread ID and `thread_source=user`, plus a turn ID and non-empty final assistant message.
- Confirmed the real Moshi/Bark comparison thread resolves as a user task while the internal title thread and guardian session are rejected.
- Preserved the existing manual-only approval filter: `auto_review` remains silent and only reviewer `user` can alert.
- Passed the full 11-check package suite, plugin validation, JSON parsing, Python compilation, ZIP integrity, secret scan, and installed-runtime dry-run branch checks.
- Built separate macOS and Windows 0.2.2 ZIPs. Windows behavior remains statically and contract tested pending real Windows end-to-end acceptance.
- Backed up the previous macOS runtime and installed the verified 0.2.2 runtime without changing Codex permissions, Hooks, configuration, or the Bark secret.
- Confirmed live Bark delivery requests for completion, reply-needed, and manual-approval tests; all three were accepted successfully by Bark.
- Merged PR #1 after all four GitHub Actions jobs passed on Ubuntu and macOS with Python 3.9 and 3.13.
- Published public GitHub Release `v0.2.2` with verified macOS and Windows ZIP assets.

## 2026-07-13

- Initialized a Lite Project and local Codex marketplace scaffold.
- Verified current Codex plugin hook discovery, `${PLUGIN_ROOT}`/`${PLUGIN_DATA}`, hook trust, user-level `notify`, and `on-request` approval behavior against current official documentation and the local Codex installation.
- Implemented a dependency-free Windows PowerShell 5.1 runtime and installer using user-scoped DPAPI.
- Implemented the macOS Python/Keychain runtime and installer.
- Added config backups, existing-notify forwarding, Hook merging, icon caching, redaction, deduplication, `chatgpt://`, and distinct Bark sounds.
- Passed package structure, JSON, secret scan, shared behavior, PowerShell delimiter, macOS config-mutator, macOS self-test, and Bark form-contract checks.
- Added and installed the local marketplace/plugin successfully in an isolated `CODEX_HOME`.
- Produced the versioned ZIP, verified compressed-data integrity, and confirmed it contains no AppleDouble, cache, or bytecode files.
- Windows real-machine end-to-end acceptance remains open because PowerShell is unavailable on the development Mac.
- Implemented v0.2 approval filtering: only a task positively resolved to the human reviewer sends Bark; `auto_review`, Full access/bypass, and unknown reviewer states stay silent.
- Removed installer mutations of `approval_policy` and `approvals_reviewer`; all Codex task permission settings are now preserved.
- Shortened completion, reply, and approval notifications to project name plus status.
- Added public-repository security/notices, a deterministic platform release builder, and separate macOS/Windows archive checks.
- Released v0.2.1 with an explicit `resolvedApprovalPolicy=never` guard, preserving silence for Full Access even when the resolved reviewer field is `user`.
- Re-ran the full 10-check package suite, plugin validation, macOS 3.9 compile/self-test, JSON parsing, ZIP integrity checks, and one live `paymentsuccess` completion push.
- Published the source as the public GitHub repository `Erica1029/codex-bark-notifier` on `main`.
- Published GitHub Release `v0.2.1` with verified macOS and Windows ZIP assets, step-by-step platform guides, contribution guidance, and a GitHub Actions test matrix.
- Added explicit attribution to Finb and Bark contributors, accurately describing this project as an independent integration with Bark's documented HTTP push interface rather than a modification of Bark source code.
