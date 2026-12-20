param(
    [Parameter(Mandatory=$true)][string]$TargetProject,
    [string]$CodexHome = (Join-Path $env:USERPROFILE '.codex'),
    [string]$RepoRoot = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'

$agents = Join-Path $TargetProject 'AGENTS.md'
$skillsRoot = Join-Path $RepoRoot 'skills'

if (Test-Path -LiteralPath $skillsRoot) {
    Get-ChildItem -LiteralPath $skillsRoot -Directory | ForEach-Object {
        $dst = Join-Path $CodexHome 'skills' $_.Name
        if (Test-Path -LiteralPath $dst) {
            Remove-Item -LiteralPath $dst -Recurse -Force
            Write-Output "SKILL_REMOVED=$dst"
        }
    }
}

$backups = Get-ChildItem -LiteralPath $TargetProject -Filter 'AGENTS.md.bak-*' -File |
    Sort-Object LastWriteTime -Descending
if (-not $backups) { throw "No AGENTS.md backup found: $TargetProject" }

$latest = $backups[0]
Copy-Item -LiteralPath $latest.FullName -Destination $agents -Force
Write-Output "AGENTS_RESTORED_FROM=$($latest.FullName)"
