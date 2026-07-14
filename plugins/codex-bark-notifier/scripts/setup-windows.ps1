[CmdletBinding()]
param(
    [switch]$SkipIconCache
)

$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT") {
    Write-Error "This installer is for Windows. Use install-macos.command on macOS."
    exit 2
}

$PluginRoot = Split-Path -Parent $PSScriptRoot
$CodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$TargetDir = Join-Path $CodexHome "notifications"
$ConfigPath = Join-Path $CodexHome "config.toml"
$HooksPath = Join-Path $CodexHome "hooks.json"
$RuntimeSource = Join-Path $PSScriptRoot "codex_bark.ps1"
$RuntimeTarget = Join-Path $TargetDir "codex_bark.ps1"
$IconSource = Join-Path $PluginRoot "assets\codex-icon.png"
$IconTarget = Join-Path $TargetDir "codex-icon.png"
$SecretFile = Join-Path $TargetDir "bark-secret.txt"
$SettingsFile = Join-Path $TargetDir "settings.json"
$PreviousNotifyFile = Join-Path $TargetDir "previous-notify.json"
$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$BackupDir = Join-Path $CodexHome "backups\codex-bark-notifier\$Timestamp"

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $encoding = New-Object Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($Path, $Content, $encoding)
}

function ConvertFrom-SecureInput {
    param([Security.SecureString]$SecureValue)
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

function Normalize-PushUrl {
    param([string]$Value)
    $uri = [Uri]$Value.Trim()
    $segments = @($uri.AbsolutePath.Trim("/").Split("/") | Where-Object { $_ })
    if (-not $uri.IsAbsoluteUri -or $uri.Scheme -ne "https" -or -not $uri.Authority -or $segments.Count -eq 0) {
        throw "Bark URL must be an HTTPS URL containing a device key."
    }
    return "https://$($uri.Authority)/$($segments[0])"
}

function Split-TopLevelToml {
    param([string]$Content)
    $match = [regex]::Match($Content, "(?m)^[ \t]*\[")
    $index = if ($match.Success) { $match.Index } else { $Content.Length }
    return @($Content.Substring(0, $index), $Content.Substring($index))
}

function Set-TopLevelTomlValue {
    param([string]$Content, [string]$Key, [string]$Value)
    $parts = Split-TopLevelToml $Content
    $top = $parts[0]
    $tail = $parts[1]
    $pattern = "(?m)^[ \t]*" + [regex]::Escape($Key) + "[ \t]*=.*$"
    $line = "$Key = $Value"
    if ([regex]::IsMatch($top, $pattern)) {
        $top = [regex]::Replace($top, $pattern, $line, 1)
    }
    else {
        if ($top.Length -gt 0 -and -not $top.EndsWith("`n")) { $top += "`r`n" }
        $top += $line + "`r`n"
    }
    return $top + $tail
}

function Set-TomlSectionValue {
    param([string]$Content, [string]$Section, [string]$Key, [string]$Value)
    $headerPattern = "(?m)^[ \t]*\[" + [regex]::Escape($Section) + "\][ \t]*$"
    $header = [regex]::Match($Content, $headerPattern)
    if (-not $header.Success) {
        if ($Content.Length -gt 0 -and -not $Content.EndsWith("`n")) { $Content += "`r`n" }
        return $Content + "`r`n[$Section]`r`n$Key = $Value`r`n"
    }
    $bodyStart = $header.Index + $header.Length
    $nextHeader = [regex]::Match($Content.Substring($bodyStart), "(?m)^[ \t]*\[")
    $bodyEnd = if ($nextHeader.Success) { $bodyStart + $nextHeader.Index } else { $Content.Length }
    $body = $Content.Substring($bodyStart, $bodyEnd - $bodyStart)
    $pattern = "(?m)^[ \t]*" + [regex]::Escape($Key) + "[ \t]*=.*$"
    $line = "$Key = $Value"
    if ([regex]::IsMatch($body, $pattern)) {
        $body = [regex]::Replace($body, $pattern, $line, 1)
    }
    else {
        if ($body.Length -gt 0 -and -not $body.EndsWith("`n")) { $body += "`r`n" }
        $body += $line + "`r`n"
    }
    return $Content.Substring(0, $bodyStart) + $body + $Content.Substring($bodyEnd)
}

function Save-ExistingNotify {
    param([string]$Content)
    $parts = Split-TopLevelToml $Content
    $match = [regex]::Match($parts[0], "(?m)^[ \t]*notify[ \t]*=[ \t]*(.+?)[ \t]*$")
    if (-not $match.Success) { return }
    $rawArray = $match.Groups[1].Value
    if ($rawArray -match "codex_bark\.ps1") { return }
    try {
        $command = @($rawArray | ConvertFrom-Json)
        if ($command.Count -gt 0) {
            Write-Utf8NoBom $PreviousNotifyFile ($command | ConvertTo-Json -Compress)
        }
    }
    catch {
        Write-Warning "Existing notify command was backed up with config but could not be forwarded automatically."
    }
}

function Merge-Hooks {
    param([string]$RuntimePath)
    if (Test-Path -LiteralPath $HooksPath) {
        try { $root = Get-Content -LiteralPath $HooksPath -Raw | ConvertFrom-Json }
        catch { throw "Existing hooks.json is invalid JSON. Backup created; installation stopped without overwriting it." }
    }
    else {
        $root = [pscustomobject]@{}
    }
    if (-not $root.PSObject.Properties["hooks"]) {
        $root | Add-Member -NotePropertyName hooks -NotePropertyValue ([pscustomobject]@{})
    }
    $hooks = $root.hooks
    $existing = @()
    if ($hooks.PSObject.Properties["PermissionRequest"]) {
        $existing = @($hooks.PermissionRequest)
    }
    $alreadyInstalled = ($existing | ConvertTo-Json -Depth 20 -Compress) -match "codex_bark\.ps1"
    if (-not $alreadyInstalled) {
        $runtimeCommandPath = $RuntimePath.Replace("\", "/")
        $handler = [pscustomobject]@{
            hooks = @(
                [pscustomobject]@{
                    type = "command"
                    command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$runtimeCommandPath`" permission-request"
                    timeout = 5
                    statusMessage = "Checking approval state"
                }
            )
        }
        $updated = @($existing + $handler)
        if ($hooks.PSObject.Properties["PermissionRequest"]) {
            $hooks.PermissionRequest = $updated
        }
        else {
            $hooks | Add-Member -NotePropertyName PermissionRequest -NotePropertyValue $updated
        }
    }

    $inputHooks = @()
    if ($hooks.PSObject.Properties["PreToolUse"]) {
        $inputHooks = @($hooks.PreToolUse)
    }
    $inputInstalled = ($inputHooks | ConvertTo-Json -Depth 20 -Compress) -match "input-request"
    if (-not $inputInstalled) {
        $runtimeCommandPath = $RuntimePath.Replace("\", "/")
        $handler = [pscustomobject]@{
            matcher = "^request_user_input$"
            hooks = @(
                [pscustomobject]@{
                    type = "command"
                    command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$runtimeCommandPath`" input-request"
                    timeout = 5
                    statusMessage = "Sending reply reminder"
                }
            )
        }
        $updated = @($inputHooks + $handler)
        if ($hooks.PSObject.Properties["PreToolUse"]) {
            $hooks.PreToolUse = $updated
        }
        else {
            $hooks | Add-Member -NotePropertyName PreToolUse -NotePropertyValue $updated
        }
    }
    Write-Utf8NoBom $HooksPath ($root | ConvertTo-Json -Depth 20)
}

function Get-LanAddress {
    try {
        $candidate = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object { $_.IPAddress -ne "127.0.0.1" -and $_.IPAddress -notlike "169.254.*" } |
            Sort-Object InterfaceMetric |
            Select-Object -First 1
        if ($candidate) { return $candidate.IPAddress }
    }
    catch { }
    $candidate = [Net.Dns]::GetHostAddresses([Net.Dns]::GetHostName()) |
        Where-Object { $_.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork -and $_.ToString() -ne "127.0.0.1" } |
        Select-Object -First 1
    if ($candidate) { return $candidate.ToString() }
    return "127.0.0.1"
}

Write-Host "Codex Bark Notifier - Windows setup"
Write-Host "Paste the full Bark push URL at the secure prompt. Input will not be displayed."
Write-Host "Do not paste the URL into Codex chat."

New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null
New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
if (Test-Path -LiteralPath $ConfigPath) { Copy-Item -LiteralPath $ConfigPath -Destination (Join-Path $BackupDir "config.toml") }
if (Test-Path -LiteralPath $HooksPath) { Copy-Item -LiteralPath $HooksPath -Destination (Join-Path $BackupDir "hooks.json") }

$secureInput = Read-Host "Bark push URL" -AsSecureString
$plainInput = ConvertFrom-SecureInput $secureInput
try { $pushUrl = Normalize-PushUrl $plainInput }
finally { $plainInput = $null }
$protected = ConvertTo-SecureString $pushUrl -AsPlainText -Force | ConvertFrom-SecureString
$protected | Set-Content -LiteralPath $SecretFile -Encoding ASCII
$pushUrl = $null

Copy-Item -LiteralPath $RuntimeSource -Destination $RuntimeTarget -Force
Copy-Item -LiteralPath $IconSource -Destination $IconTarget -Force

$lanAddress = Get-LanAddress
Write-Utf8NoBom $SettingsFile (@{ icon_url = "http://${lanAddress}:8765/codex-icon.png" } | ConvertTo-Json -Compress)

$config = if (Test-Path -LiteralPath $ConfigPath) { Get-Content -LiteralPath $ConfigPath -Raw } else { "" }
Save-ExistingNotify $config
$runtimeTomlPath = $RuntimeTarget.Replace("\", "/")
$notifyValue = '["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "' + $runtimeTomlPath + '", "notify"]'
$config = Set-TopLevelTomlValue $config "notify" $notifyValue
$config = Set-TomlSectionValue $config "features" "hooks" "true"
Write-Utf8NoBom $ConfigPath $config

Merge-Hooks $RuntimeTarget

Write-Host "Configuration installed. Backup: $BackupDir"
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $RuntimeTarget check

if (-not $SkipIconCache) {
    Write-Host ""
    Write-Host "Keep the iPhone and PC on the same Wi-Fi."
    Write-Host "A temporary icon server will open. Allow Private network access if Windows asks."
    $arguments = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$RuntimeTarget`"", "serve-icon")
    $server = Start-Process -FilePath "powershell.exe" -ArgumentList $arguments -PassThru
    try {
        Start-Sleep -Seconds 1
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $RuntimeTarget test-complete
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $RuntimeTarget test-approval
        Read-Host "After both Bark alerts arrive and the Codex icon is visible, press Enter"
    }
    finally {
        if ($server -and -not $server.HasExited) { Stop-Process -Id $server.Id -Force }
    }
}

Write-Host ""
Write-Host "Setup complete."
Write-Host "1. Restart Codex."
Write-Host "2. Review and trust the new PermissionRequest and PreToolUse Hooks."
Write-Host "3. In the desktop sidebar select Set up Remote and pair the ChatGPT mobile app."
Write-Host "The installer preserved all existing Codex permission settings."
exit 0
