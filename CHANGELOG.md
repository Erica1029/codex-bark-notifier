# Changelog

## 0.3.0 - 2026-12-14

- Added a dedicated Mac download with a single top-level launcher and a Chinese first-run guide.
- Test the proposed address, prompt for receipt and save it in Keychain only after confirmation. Accept the address copied by Bark or a bare default device key.
- Back up existing settings, preserve unrelated hooks and external notify commands, and roll back files on installation errors.
- Support asynchronous question cards on macOS. Keep the desktop sidebar label and HTTPS Codex icon for all notification types.
- Added package parity, clean-install and native macOS checks. Windows retains its previous installer.

## 0.2.4 - macOS update

- Use the local Codex desktop project display name as the notification title for completion, reply and manual approval alerts. Fall back to Codex when the project is unknown.
- Load the existing Codex icon over HTTPS on replacement iPhones. Keep local icon caching available on request.
- Add an in-place macOS updater that backs up the runtime and preserves Keychain, configuration, permissions and hooks.
- Preserve the exact interactive question handler from 0.2.3. Windows behavior is unchanged from 0.2.3.

## 0.2.3 - 2026-07-14

- Added an exact `PreToolUse` hook for `request_user_input` so interactive Codex question cards send an immediate reply-needed alert.
- Kept automatic permission review, Full Access, internal sessions, and unrelated tools silent.
- Added per-tool-call deduplication so multiple question cards in one turn can each alert once.

## 0.2.2 - 2026-07-14

- Suppressed false completion alerts from automatic thread-title generation.
- Suppressed completion and reply alerts from guardian and spawned-agent sessions.
- Required a persisted `thread_source=user` task, a turn ID, and a non-empty final assistant message before sending completion or reply-needed alerts.
- Kept the existing manual-only approval filter and sound mapping unchanged.

## 0.2.1 - 2026-07-13

- Made Full Access explicit in the approval filter: `resolvedApprovalPolicy=never` never sends an approval alert.
- Kept `Approve for me` / Auto-review silent; only a confirmed `user` reviewer can trigger `healthnotification`.
- Made the test suite compatible with the older Python bundled by macOS.
- Added step-by-step macOS and Windows installation guides plus GitHub Actions package tests.

## 0.2.0 - 2026-07-13

- Changed approval alerts to fire only when the current Codex Desktop task is positively identified as waiting for the human reviewer.
- Kept `Approve for me`, Full access, bypass, and unknown reviewer states silent.
- Preserved all existing Codex permission and reviewer settings during installation.
- Shortened every notification to project name plus status so the full message fits on the lock screen.
- Added platform-specific macOS and Windows release archives and public-repository safety documentation.

## 0.1.0 - 2026-07-13

- Added Windows-first one-click setup using PowerShell and user-scoped DPAPI secret storage.
- Added macOS setup using Python and macOS Keychain.
- Added completion, reply-needed, and permission-request Bark alerts.
- Added `paymentsuccess` and `healthnotification` sound mapping.
- Added `chatgpt://` handoff, icon caching, deduplication, config backups, and existing-notify forwarding.
- Added a local Codex marketplace and setup/diagnostic Skill.
