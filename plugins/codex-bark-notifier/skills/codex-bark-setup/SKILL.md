---
name: codex-bark-setup
description: Configure, test, diagnose, or explain Codex-to-Bark notifications and ChatGPT mobile Remote on Windows or macOS. Use when the user wants Bark alerts for completed Codex tasks, confirmed manual approval requests, or waiting-for-reply states.
---

# Codex Bark Setup

## Safety

- Never ask the user to paste a Bark push URL into chat or a Codex tool call.
- The user must enter it only in the platform installer prompt.
- Do not read, print, log, export, or migrate the stored secret.
- Do not enable `danger-full-access` unless the user separately and explicitly requests it.
- Preserve the user's current Codex permission and reviewer settings.
- Bark only notifies; approval remains in ChatGPT mobile Remote.

## Setup routing

1. Identify the host OS without changing state.
2. Ask the user to open a native terminal in the extracted package root.
3. Windows: run `install-windows.cmd` (preferred) or `install-windows.ps1`.
4. macOS: run `./install-macos.command`.
5. Restart Codex and have the user review/trust the exact `request_user_input` Hook and the manual-approval Hook.
6. Pair ChatGPT mobile Remote from the desktop sidebar using `Set up Remote`.

Do not run the secret-entry installer inside an agent-captured terminal because the Bark URL must remain outside the conversation and tool transcript.

## Diagnosis

- Windows check: run `powershell.exe -NoProfile -File "$HOME\.codex\notifications\codex_bark.ps1" check`.
- macOS check: run `/usr/bin/python3 ~/.codex/notifications/codex_bark.py check`.
- Test completion, `request_user_input`, and approval separately; do not claim Remote approval works until verified from the phone.
- If the Hook is skipped, direct the user to Codex's Hook trust review rather than weakening trust policy.
- Approval alerts are intentionally fail-closed: send only when the current desktop task is positively identified as using the human reviewer (`user`). `auto_review`, Full access, and unknown reviewer state stay silent.
- Reply alerts use an exact `PreToolUse` matcher for `request_user_input`; unrelated tools, internal sessions, and generic automatic review must remain silent.
