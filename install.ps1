#Requires -Version 5.0
# install.ps1 — install / update the Agent Skills library on Windows (no git clone needed).
#
# Installs ONLY the skills this library provides (top-level directories that contain a
# SKILL.md) into your agent skills directory. Each of THOSE skills is clean-replaced;
# any other skill you already have is left fully untouched.
#
# Usage:
#   irm https://raw.githubusercontent.com/duysqubix/skills/main/install.ps1 | iex
#
# Env overrides: $env:AGENTS_SKILLS_DIR, $env:CLAUDE_SKILLS_DIR, $env:SKILLS_REPO, $env:SKILLS_BRANCH
#
# Session hook: adds one SessionStart hook to Claude Code's settings ($env:CLAUDE_SETTINGS_FILE,
# default ~\.claude\settings.json) that prints the top of the using-agent-skills router at startup,
# after /clear and after every compaction. Added once, with a .bak-skills backup; never fails the
# install. Off: $env:SKILLS_SESSION_HOOK = '0'.
$ErrorActionPreference = 'Stop'

function Add-SessionHook([string]$Dest, [string]$Settings) {
    try {
        $skill = Join-Path $Dest 'using-agent-skills\SKILL.md'
        if ($env:SKILLS_SESSION_HOOK -eq '0' -or -not (Test-Path -LiteralPath $skill)) { return 'not added (turned off, or the router is missing)' }
        if (-not (Test-Path -LiteralPath $Settings) -and -not (Get-Command claude -ErrorAction SilentlyContinue)) { return 'not added (Claude Code not found)' }
        $raw = if (Test-Path -LiteralPath $Settings) { [IO.File]::ReadAllText($Settings) } else { '' }
        $data = if ($raw.Trim()) { $raw | ConvertFrom-Json } else { New-Object PSObject }
        if (-not $data.PSObject.Properties['hooks']) { $data | Add-Member -NotePropertyName hooks -NotePropertyValue (New-Object PSObject) }
        $ss = @($data.hooks.SessionStart | Where-Object { $_ })
        if (@($ss | ForEach-Object { $_.hooks } | Where-Object { "$($_.command)" -like '*session-card*' }).Count) { return "already in $Settings" }
        # Inline PowerShell, not a .ps1 file, so no execution policy blocks it. It prints SKILL.md without its
        # front matter, down to the session-card-end marker (as scripts/session-card.sh does elsewhere).
        # No double quotes inside: Windows strips them when the command is passed to powershell.exe.
        $cmd = @'
[Console]::OutputEncoding = [Text.Encoding]::UTF8; $f = 'SKILLPATH'; if (Test-Path -LiteralPath $f) { $t = [IO.File]::ReadAllText($f) -replace '(?s)\A---\r?\n.*?\r?\n---\r?\n', ''; $i = $t.IndexOf('<!-- session-card-end'); if ($i -ge 0) { $t = $t.Substring(0, $i) }; [Console]::Out.Write('Skill router (using-agent-skills), printed by a session hook at startup and after compaction. Pick skills with it; invoke using-agent-skills for the family tables under these routes.' + [char]10 + [char]10 + $t) }
'@
        $cmd = $cmd.Replace('SKILLPATH', $skill.Replace("'", "''"))
        $ss += [pscustomobject]@{ matcher = 'startup|clear|compact'; hooks = @([pscustomobject]@{ type = 'command'; shell = 'powershell'; command = $cmd }) }
        if ($data.hooks.PSObject.Properties['SessionStart']) { $data.hooks.SessionStart = $ss } else { $data.hooks | Add-Member -NotePropertyName SessionStart -NotePropertyValue $ss }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Settings) | Out-Null
        $utf8 = New-Object Text.UTF8Encoding $false
        if ($raw) { [IO.File]::WriteAllText("$Settings.bak-skills", $raw, $utf8) }
        [IO.File]::WriteAllText($Settings, ($data | ConvertTo-Json -Depth 64), $utf8)
        if ($raw) { return "added to $Settings (backup: $Settings.bak-skills)" } else { return "added to $Settings" }
    } catch { return "not added ($($_.Exception.Message)); add it by hand, see using-agent-skills\reference\update.md" }
}

$Repo   = if ($env:SKILLS_REPO)       { $env:SKILLS_REPO }       else { 'duysqubix/skills' }
$Branch = if ($env:SKILLS_BRANCH)     { $env:SKILLS_BRANCH }     else { 'main' }
$Dest   = if ($env:AGENTS_SKILLS_DIR) { $env:AGENTS_SKILLS_DIR } else { Join-Path $env:USERPROFILE '.agents\skills' }
$ClaudeDir = if ($env:CLAUDE_SKILLS_DIR) { $env:CLAUDE_SKILLS_DIR } else { Join-Path $env:USERPROFILE '.claude\skills' }
$Url    ="https://github.com/$Repo/archive/refs/heads/$Branch.zip"

$Tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('skills-' + [guid]::NewGuid().ToString())
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
try {
    $Zip = Join-Path $Tmp 'skills.zip'
    Write-Host "Downloading $Repo@$Branch ..."
    Invoke-WebRequest -Uri $Url -OutFile $Zip -UseBasicParsing
    Expand-Archive -Path $Zip -DestinationPath $Tmp -Force

    $Src = Get-ChildItem -Path $Tmp -Directory | Where-Object { $_.Name -like 'skills-*' } | Select-Object -First 1
    if (-not $Src) { throw 'could not locate the extracted repository' }

    New-Item -ItemType Directory -Force -Path $Dest | Out-Null

    $installed = 0
    Get-ChildItem -Path $Src.FullName -Directory | ForEach-Object {
        if (Test-Path (Join-Path $_.FullName 'SKILL.md')) {
            $target = Join-Path $Dest $_.Name
            if (Test-Path $target) { Remove-Item -Recurse -Force $target }   # clean-replace ONLY this repo's skill
            Copy-Item -Recurse -Force -Path $_.FullName -Destination $target
            $installed++
            Write-Host "  + $($_.Name)"
        }
    }
    if ($installed -eq 0) { throw "no skills (SKILL.md directories) found in $Repo@$Branch" }

    # Skills this library no longer ships: remove each one, with its Claude junction.
    # The junction goes first, and with .Delete(), which never touches its target.
    foreach ($name in @('ableton-mcp')) {
        $target = Join-Path $Dest $name
        $link = Get-Item -Force -ErrorAction SilentlyContinue -Path (Join-Path $ClaudeDir $name)
        if ($link -and $link.LinkType -and "$($link.Target)" -eq $target) { $link.Delete() }
        if (Test-Path $target) { Remove-Item -Recurse -Force $target; Write-Host "  - $name (retired)" }
    }

    # Codex reads $Dest directly; Claude Code reads $ClaudeDir, so link each skill there
    # (junctions need no admin). Never touch an entry that already exists.
    New-Item -ItemType Directory -Force -Path $ClaudeDir | Out-Null
    $linked = 0
    Get-ChildItem -Path $Dest -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'SKILL.md') } | ForEach-Object {
        $link = Join-Path $ClaudeDir $_.Name
        if (-not (Test-Path $link)) {
            New-Item -ItemType Junction -Path $link -Target $_.FullName | Out-Null
            $linked++
        }
    }

    $settingsFile = if ($env:CLAUDE_SETTINGS_FILE) { $env:CLAUDE_SETTINGS_FILE } else { Join-Path $env:USERPROFILE '.claude\settings.json' }
    $hookNote = Add-SessionHook -Dest $Dest -Settings $settingsFile

    Write-Host ''
    Write-Host "Installed/updated $installed skill(s) into $Dest"
    if ($linked -gt 0) { Write-Host "Linked $linked new skill(s) into $ClaudeDir for Claude Code" }
    Write-Host "Session hook: $hookNote"
    Write-Host "Your other skills in $Dest were left untouched."
    Write-Host 'Start a new agent session to pick them up.'
}
finally {
    Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}
