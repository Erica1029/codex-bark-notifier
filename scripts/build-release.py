#!/usr/bin/env python3
"""Build secret-free platform ZIPs from explicit allowlists."""

from __future__ import annotations

import json
import shutil
import stat
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "codex-bark-notifier"
DIST = ROOT / "dist"
SHARED = [
    "README.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "NOTICE.md",
    "SECURITY.md",
    ".agents/plugins/marketplace.json",
    "plugins/codex-bark-notifier/.codex-plugin/plugin.json",
    "plugins/codex-bark-notifier/assets/codex-icon.png",
    "plugins/codex-bark-notifier/skills/codex-bark-setup/SKILL.md",
]
PLATFORMS = {
    "macOS": [
        "docs/INSTALL-macOS.md",
        "install-macos.command",
        "update-macos.command",
        "extras/set-project-name.command",
        "extras/cache-icon.command",
        "plugins/codex-bark-notifier/hooks/macos.json",
        "plugins/codex-bark-notifier/scripts/codex_bark.py",
        "plugins/codex-bark-notifier/scripts/setup-macos.py",
        "plugins/codex-bark-notifier/scripts/mac_config.py",
        "plugins/codex-bark-notifier/scripts/update-macos.py",
    ],
    "Windows": [
        "docs/INSTALL-Windows.md",
        "install-windows.cmd",
        "install-windows.ps1",
        "plugins/codex-bark-notifier/hooks/windows.json",
        "plugins/codex-bark-notifier/scripts/codex_bark.ps1",
        "plugins/codex-bark-notifier/scripts/setup-windows.ps1",
    ],
}


def version() -> str:
    manifest = json.loads((PLUGIN / ".codex-plugin" / "plugin.json").read_text())
    return str(manifest["version"])


def build(platform: str, files: list[str]) -> Path:
    package_name = f"Codex-Bark-Notifier-{platform}-{version()}"
    archive = DIST / f"{package_name}.zip"
    staging = DIST / package_name
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for relative in SHARED + files:
        source = ROOT / relative
        if not source.is_file():
            raise FileNotFoundError(relative)
        destination = staging / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(staging.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(DIST).as_posix()
            info = zipfile.ZipInfo(relative, date_time=(2026, 7, 13, 12, 0, 0))
            mode = path.stat().st_mode
            executable = bool(mode & stat.S_IXUSR)
            info.external_attr = ((0o755 if executable else 0o644) & 0xFFFF) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, path.read_bytes())
    shutil.rmtree(staging)
    return archive


def build_mac_download() -> Path:
    """A Finder-friendly package with only one top-level launcher, linked from README."""
    archive = ROOT / "downloads" / "Codex-Bark-Mac.zip"
    archive.parent.mkdir(exist_ok=True)
    files = [
        "install-macos.command",
        "使用说明.txt",
        "LICENSE",
        "NOTICE.md",
        "extras/cache-icon.command",
        "extras/set-project-name.command",
        "docs/INSTALL-macOS.md",
        "plugins/codex-bark-notifier/scripts/setup-macos.py",
        "plugins/codex-bark-notifier/scripts/mac_config.py",
        "plugins/codex-bark-notifier/scripts/codex_bark.py",
        "plugins/codex-bark-notifier/assets/codex-icon.png",
    ]
    with zipfile.ZipFile(archive, "w") as bundle:
        for relative in files:
            item = zipfile.ZipInfo("Codex-Bark-Mac/" + relative, date_time=(2026, 12, 14, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (0o100755 if relative.endswith(".command") else 0o100644) << 16
            item.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(item, (ROOT / relative).read_bytes())
    return archive


def main() -> int:
    if "--mac-download" in sys.argv[1:]:
        print(build_mac_download().relative_to(ROOT))
        return 0
    DIST.mkdir(exist_ok=True)
    for platform, files in PLATFORMS.items():
        print(build(platform, files).relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
