param(
    [Parameter(Mandatory=$true)][string]$TargetProject,
    [string]$CodexHome = (Join-Path $env:USERPROFILE '.codex')
)

$ErrorActionPreference = 'Stop'

$agents = Join-Path $TargetProject 'AGENTS.md'
$skillDir = Join-Path $CodexHome 'skills\game-cheat'
$skillDst = Join-Path $skillDir 'SKILL.md'

$backups = Get-ChildItem -LiteralPath $TargetProject -Filter 'AGENTS.md.bak-*' -File |
    Sort-Object LastWriteTime -Descending
if (-not $backups) { throw "未找到 AGENTS.md 备份: $TargetProject" }

$latest = $backups[0]
Copy-Item -LiteralPath $latest.FullName -Destination $agents -Force
Write-Output "AGENTS_RESTORED_FROM=$($latest.FullName)"

if (Test-Path -LiteralPath $skillDst) {
    Remove-Item -LiteralPath $skillDst -Force
    Write-Output "SKILL_REMOVED=$skillDst"
}
