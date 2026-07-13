# Security Policy

## Secrets

Never include a Bark push URL, device key, screenshot containing the key, Keychain export, or DPAPI secret file in an Issue, pull request, log, or test fixture.

If a Bark key is exposed, replace it in Bark before reporting the problem. Describe the issue using redacted examples only.

## Reporting

For a vulnerability, use GitHub's private vulnerability reporting or a private security advisory when available. Do not open a public Issue containing exploitable details or credentials.

## Scope

The notifier sends alerts only. It must never return an allow/deny decision from a permission Hook, expose an approval endpoint, or weaken Codex permission settings.
