# Codex Bark Notifier

## Read order

1. `README.md`
2. `docs/Project-Overview.md`
3. `docs/Implementation-Notes.md`

## Boundaries

- Never place a real Bark push URL, device key, or decrypted secret in this repository, chat, logs, tests, or screenshots.
- Preserve existing Codex configuration where possible and create timestamped backups before installer changes.
- Do not default users to `danger-full-access`; only set interactive approval handling.
- Bark only notifies and opens ChatGPT. Approval remains in ChatGPT mobile Remote.
- Do not invent task-specific ChatGPT deep links. Use the verified `chatgpt://` app scheme.

## Verification

- Validate the plugin manifest with the bundled `plugin-creator` validator.
- Run `python3 tests/test_package.py` on macOS/Linux.
- Parse every JSON file and compile the macOS Python runtime.
- Windows PowerShell execution must be verified on Windows before claiming full Windows end-to-end acceptance.

## Documentation ownership

- `README.md`: user setup and troubleshooting.
- `docs/Project-Log.md`: verified implementation history.
- `docs/Decision-Log.md`: durable design and security decisions.
- `docs/Implementation-Notes.md`: maintenance contracts and platform differences.
