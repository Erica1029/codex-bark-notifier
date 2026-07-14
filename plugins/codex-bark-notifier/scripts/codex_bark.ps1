param(
    [Parameter(Position = 0)]
    [string]$Mode = "check",
    [Parameter(Position = 1)]
    [string]$Payload = ""
)

$ErrorActionPreference = "Stop"
$CodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$BaseDir = Join-Path $CodexHome "notifications"
$SecretFile = Join-Path $BaseDir "bark-secret.txt"
$SettingsFile = Join-Path $BaseDir "settings.json"
$StateFile = Join-Path $BaseDir "state.json"
$PreviousNotifyFile = Join-Path $BaseDir "previous-notify.json"
$IconFile = Join-Path $BaseDir "codex-icon.png"
$ChatGptUrl = "chatgpt://"
$IconPort = 8765
$SessionRoots = @(
    (Join-Path $CodexHome "sessions"),
    (Join-Path $CodexHome "archived_sessions")
)

function Get-PropertyValue {
    param($Object, [string]$Name)
    if ($null -eq $Object) { return $null }
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) { return $null }
    return $property.Value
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

function ConvertFrom-ProtectedString {
    param([string]$EncryptedValue)
    $secure = $EncryptedValue | ConvertTo-SecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

function Get-PushUrl {
    try {
        if (-not (Test-Path -LiteralPath $SecretFile)) { return $null }
        $plain = ConvertFrom-ProtectedString (Get-Content -LiteralPath $SecretFile -Raw)
        return Normalize-PushUrl $plain
    }
    catch {
        return $null
    }
}

function Get-IconUrl {
    try {
        if (-not (Test-Path -LiteralPath $SettingsFile)) { return $null }
        $settings = Get-Content -LiteralPath $SettingsFile -Raw | ConvertFrom-Json
        return [string](Get-PropertyValue $settings "icon_url")
    }
    catch {
        return $null
    }
}

function Get-SafeText {
    param($Value, [int]$Limit)
    $text = [string]$Value
    $text = [regex]::Replace($text, "https?://\S+", "[link]", "IgnoreCase")
    $text = [regex]::Replace(
        $text,
        "(?i)\b(api[_ -]?key|token|password|secret)\b\s*[:=]\s*\S+",
        '$1=[redacted]'
    )
    $text = [regex]::Replace($text, "\s+", " ").Trim()
    if ($text.Length -gt $Limit) { return $text.Substring(0, $Limit - 1) + "…" }
    return $text
}

function Get-TaskName {
    param($Event)
    $cwd = [string](Get-PropertyValue $Event "cwd")
    if ($cwd) {
        $leaf = Split-Path -Leaf $cwd
        if ($leaf) { return Get-SafeText $leaf 32 }
    }
    return "Codex"
}

function Test-NeedsInput {
    param([string]$Message)
    if (-not $Message) { return $false }
    if ($Message.TrimEnd().EndsWith("?") -or $Message.TrimEnd().EndsWith("？")) { return $true }
    return $Message -match "(?i)(需要你|请你|请选择|请确认|请提供|回复我|waiting for your|need your).{0,32}(回复|选择|确认|提供|answer|reply|choose|confirm)"
}

function Get-EventThreadId {
    param($Event)
    $threadId = [string](Get-PropertyValue $Event "session_id")
    if (-not $threadId) { $threadId = [string](Get-PropertyValue $Event "thread-id") }
    return $threadId
}

function Test-UserThread {
    param([string]$ThreadId)
    if ($ThreadId -notmatch "^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$") {
        return $false
    }
    foreach ($root in $SessionRoots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        try {
            $files = Get-ChildItem -LiteralPath $root -Filter "*$ThreadId.jsonl" -File -Recurse -ErrorAction Stop
        }
        catch { continue }
        foreach ($file in $files) {
            try {
                $metadata = Get-Content -LiteralPath $file.FullName -TotalCount 1 -ErrorAction Stop | ConvertFrom-Json
            }
            catch { continue }
            if ((Get-PropertyValue $metadata "type") -ne "session_meta") { continue }
            $payload = Get-PropertyValue $metadata "payload"
            if ([string](Get-PropertyValue $payload "id") -ne $ThreadId) { continue }
            return ([string](Get-PropertyValue $payload "thread_source")) -eq "user"
        }
    }
    return $false
}

function Test-UserTurn {
    param($Event)
    $threadId = Get-EventThreadId $Event
    $turnId = [string](Get-PropertyValue $Event "turn_id")
    if (-not $turnId) { $turnId = [string](Get-PropertyValue $Event "turn-id") }
    $message = [string](Get-PropertyValue $Event "last-assistant-message")
    if (-not $threadId -or -not $turnId -or -not $message.Trim()) { return $false }
    return Test-UserThread $threadId
}

function Get-DesktopReviewer {
    param($Event)
    $sessionId = [string](Get-PropertyValue $Event "session_id")
    if (-not $sessionId) { $sessionId = [string](Get-PropertyValue $Event "thread-id") }
    if (-not $sessionId) { return $null }

    $roots = @()
    if ($env:CODEX_BARK_LOG_ROOT) { $roots += $env:CODEX_BARK_LOG_ROOT }
    if ($env:LOCALAPPDATA) {
        $roots += (Join-Path $env:LOCALAPPDATA "OpenAI\Codex\Logs")
        $roots += (Join-Path $env:LOCALAPPDATA "OpenAI\Codex\logs")
        $roots += (Join-Path $env:LOCALAPPDATA "com.openai.codex\Logs")
    }
    if ($env:APPDATA) {
        $roots += (Join-Path $env:APPDATA "OpenAI\Codex\Logs")
        $roots += (Join-Path $env:APPDATA "Codex\logs")
        $roots += (Join-Path $env:APPDATA "com.openai.codex\logs")
    }

    $files = @()
    foreach ($root in ($roots | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        $files += Get-ChildItem -LiteralPath $root -Filter "codex-desktop-*.log" -File -Recurse -ErrorAction SilentlyContinue
    }
    $marker = "conversationId=$sessionId"
    foreach ($file in ($files | Sort-Object LastWriteTime -Descending | Select-Object -First 12)) {
        try { $lines = @(Get-Content -LiteralPath $file.FullName -Tail 2500 -ErrorAction Stop) }
        catch { continue }
        for ($index = $lines.Count - 1; $index -ge 0; $index--) {
            $line = [string]$lines[$index]
            if (-not $line.Contains($marker)) { continue }
            $policy = [regex]::Match($line, "\bresolvedApprovalPolicy=([A-Za-z0-9_-]+)")
            if ($policy.Success -and $policy.Groups[1].Value -eq "never") { return $null }
            $match = [regex]::Match($line, "\bresolvedApprovalsReviewer=([A-Za-z0-9_-]+)")
            if ($match.Success) { return $match.Groups[1].Value }
        }
    }
    return $null
}

function Test-ManualApprovalRequired {
    param($Event)
    $permissionMode = [string](Get-PropertyValue $Event "permission_mode")
    if ($permissionMode -in @("dontAsk", "bypassPermissions")) { return $false }
    return (Get-DesktopReviewer $Event) -eq "user"
}

function Get-EventKey {
    param([string]$Prefix, $Event)
    $parts = @(
        $Prefix,
        (Get-PropertyValue $Event "session_id"),
        (Get-PropertyValue $Event "thread-id"),
        (Get-PropertyValue $Event "turn_id"),
        (Get-PropertyValue $Event "turn-id"),
        (Get-PropertyValue $Event "tool_name"),
        (Get-PropertyValue $Event "tool_use_id"),
        (Get-PropertyValue $Event "tool-use-id")
    )
    $bytes = [Text.Encoding]::UTF8.GetBytes(($parts -join "|"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $hash = $sha.ComputeHash($bytes)
        return $Prefix + ":" + (($hash | ForEach-Object { $_.ToString("x2") }) -join "")
    }
    finally {
        $sha.Dispose()
    }
}

function Claim-Event {
    param([string]$Key, [switch]$Remove)
    New-Item -ItemType Directory -Path $BaseDir -Force | Out-Null
    $state = @{}
    if (Test-Path -LiteralPath $StateFile) {
        try {
            $loaded = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
            foreach ($property in $loaded.PSObject.Properties) {
                if ([double]$property.Value -ge ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - 86400)) {
                    $state[$property.Name] = [double]$property.Value
                }
            }
        }
        catch { $state = @{} }
    }
    if ($Remove) {
        $state.Remove($Key)
        $claimed = $true
    }
    elseif ($state.ContainsKey($Key)) {
        $claimed = $false
    }
    else {
        $state[$Key] = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $claimed = $true
    }
    $encoding = New-Object Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($StateFile, ($state | ConvertTo-Json -Compress), $encoding)
    return $claimed
}

function Send-Bark {
    param([string]$Body, [bool]$Urgent)
    $pushUrl = Get-PushUrl
    if (-not $pushUrl) { return $false }
    $fields = @{
        title = "Codex"
        body = $Body
        group = "Codex"
        sound = if ($Urgent) { "healthnotification" } else { "paymentsuccess" }
        level = if ($Urgent) { "timeSensitive" } else { "active" }
        isArchive = "1"
        url = $ChatGptUrl
    }
    $iconUrl = Get-IconUrl
    if ($iconUrl) { $fields.icon = $iconUrl }
    try {
        $response = Invoke-RestMethod -Uri $pushUrl -Method Post -Body $fields -ContentType "application/x-www-form-urlencoded" -TimeoutSec 3
        $code = Get-PropertyValue $response "code"
        return ($null -eq $code -or [int]$code -eq 200)
    }
    catch {
        return $false
    }
}

function Forward-ExistingNotify {
    param([string]$RawPayload)
    try {
        if (-not (Test-Path -LiteralPath $PreviousNotifyFile)) { return }
        $parts = @(Get-Content -LiteralPath $PreviousNotifyFile -Raw | ConvertFrom-Json)
        if ($parts.Count -eq 0) { return }
        $executable = [string]$parts[0]
        $arguments = @()
        if ($parts.Count -gt 1) { $arguments += $parts[1..($parts.Count - 1)] }
        $arguments += $RawPayload
        & $executable @arguments *> $null
    }
    catch { }
}

function Handle-Notify {
    param([string]$RawPayload)
    Forward-ExistingNotify $RawPayload
    try { $event = $RawPayload | ConvertFrom-Json }
    catch { return }
    if ((Get-PropertyValue $event "type") -ne "agent-turn-complete") { return }
    if (-not (Test-UserTurn $event)) { return }
    $key = Get-EventKey "complete" $event
    if (-not (Claim-Event $key)) { return }
    $task = Get-TaskName $event
    $last = Get-SafeText (Get-PropertyValue $event "last-assistant-message") 180
    $urgent = Test-NeedsInput $last
    if ($urgent) {
        $body = "💬「$task」等待回复"
    }
    else {
        $body = "✅「$task」已完成"
    }
    if (-not (Send-Bark $body $urgent)) { Claim-Event $key -Remove | Out-Null }
}

function Handle-PermissionRequest {
    param([string]$RawPayload)
    try { $event = $RawPayload | ConvertFrom-Json }
    catch { return }
    if (-not (Test-ManualApprovalRequired $event)) { return }
    $key = Get-EventKey "permission" $event
    if (-not (Claim-Event $key)) { return }
    $task = Get-TaskName $event
    $body = "⚠️「$task」需要批准"
    if (-not (Send-Bark $body $true)) { Claim-Event $key -Remove | Out-Null }
}

function Handle-InputRequest {
    param([string]$RawPayload)
    try { $event = $RawPayload | ConvertFrom-Json }
    catch { return }
    if ((Get-PropertyValue $event "tool_name") -ne "request_user_input") { return }
    if (-not (Test-UserThread (Get-EventThreadId $event))) { return }
    $key = Get-EventKey "input" $event
    if (-not (Claim-Event $key)) { return }
    $task = Get-TaskName $event
    $body = "💬「$task」等待回复"
    if (-not (Send-Bark $body $true)) { Claim-Event $key -Remove | Out-Null }
}

function Send-Test {
    param([string]$Kind)
    switch ($Kind) {
        "complete" { $ok = Send-Bark "✅「Bark 通知测试」已完成" $false }
        "approval" { $ok = Send-Bark "⚠️「Bark 通知测试」需要批准" $true }
        "input" { $ok = Send-Bark "💬「Bark 通知测试」等待回复" $true }
        default { throw "Unknown test kind." }
    }
    if ($ok) { Write-Host "Sent $Kind test notification."; return 0 }
    Write-Error "Send failed. Run setup again and check network access."
    return 1
}

function Start-IconServer {
    if (-not (Test-Path -LiteralPath $IconFile)) { throw "Missing icon: $IconFile" }
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Any, $IconPort)
    $listener.Start()
    Write-Host "Temporary icon server listening on port $IconPort. Press Ctrl+C to stop."
    try {
        while ($true) {
            $client = $listener.AcceptTcpClient()
            try {
                $stream = $client.GetStream()
                $reader = New-Object IO.StreamReader($stream, [Text.Encoding]::ASCII, $false, 1024, $true)
                $requestLine = $reader.ReadLine()
                while (($line = $reader.ReadLine()) -ne $null -and $line -ne "") { }
                if ($requestLine -match "^GET /codex-icon\.png ") {
                    $bytes = [IO.File]::ReadAllBytes($IconFile)
                    $header = "HTTP/1.1 200 OK`r`nContent-Type: image/png`r`nContent-Length: $($bytes.Length)`r`nCache-Control: public, max-age=31536000`r`nConnection: close`r`n`r`n"
                    $headerBytes = [Text.Encoding]::ASCII.GetBytes($header)
                    $stream.Write($headerBytes, 0, $headerBytes.Length)
                    $stream.Write($bytes, 0, $bytes.Length)
                }
                else {
                    $headerBytes = [Text.Encoding]::ASCII.GetBytes("HTTP/1.1 404 Not Found`r`nContent-Length: 0`r`nConnection: close`r`n`r`n")
                    $stream.Write($headerBytes, 0, $headerBytes.Length)
                }
                $stream.Flush()
            }
            finally {
                $client.Close()
            }
        }
    }
    finally {
        $listener.Stop()
    }
}

function Show-Check {
    Write-Host ("Bark secret: " + $(if (Get-PushUrl) { "configured" } else { "missing or invalid" }))
    Write-Host ("Codex icon: " + $(if (Test-Path -LiteralPath $IconFile) { "ready" } else { "missing" }))
    $iconUrl = Get-IconUrl
    if ($iconUrl) { Write-Host "Icon URL: $iconUrl" }
}

try {
    switch ($Mode.ToLowerInvariant()) {
        "notify" { Handle-Notify $Payload; exit 0 }
        "permission-request" { Handle-PermissionRequest ([Console]::In.ReadToEnd()); exit 0 }
        "input-request" { Handle-InputRequest ([Console]::In.ReadToEnd()); exit 0 }
        "test-complete" { exit (Send-Test "complete") }
        "test-approval" { exit (Send-Test "approval") }
        "test-input" { exit (Send-Test "input") }
        "serve-icon" { Start-IconServer; exit 0 }
        "check" { Show-Check; exit 0 }
        default { Write-Error "Unknown mode: $Mode"; exit 2 }
    }
}
catch {
    if ($Mode -in @("notify", "permission-request", "input-request")) { exit 0 }
    Write-Error $_.Exception.Message
    exit 1
}
