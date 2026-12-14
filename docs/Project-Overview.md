# Project Overview

- Goal: package the Codex → Bark → ChatGPT Remote workflow so another Codex user can configure it by pasting one Bark push URL and receive only actionable alerts.
- Primary quick start: macOS with local Codex and an iPhone running Bark.
- Also supported: Windows 10/11 with the existing PowerShell installer.
- Non-goals: direct approval inside Bark, public approval endpoints, custom Bark builds, task-specific deep links, or automatic `danger-full-access`.
- Done when: plugin structure validates, installers preserve permission settings and configuration backups, secrets are platform-protected, only confirmed human approvals and real user question cards alert, notification contracts pass tests, and separate macOS/Windows ZIPs are produced.
