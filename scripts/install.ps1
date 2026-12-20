param(
    [Parameter(Mandatory=$true)][string]$TargetProject,
    [string]$CodexHome = (Join-Path $env:USERPROFILE '.codex'),
    [string]$RepoRoot = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'

$agents = Join-Path $TargetProject 'AGENTS.md'
$contract = Join-Path $RepoRoot 'contracts\AGENTS.md'
$skillSrc = Join-Path $RepoRoot 'skills\game-cheat\SKILL.md'
$skillDir = Join-Path $CodexHome 'skills\game-cheat'
$skillDst = Join-Path $skillDir 'SKILL.md'
$marker = '## 通用执行代理契约'

if (-not (Test-Path -LiteralPath $TargetProject)) { throw "TargetProject 目录不存在: $TargetProject" }
if (-not (Test-Path -LiteralPath $contract)) { throw "契约文件不存在: $contract" }
if (-not (Test-Path -LiteralPath $skillSrc)) { throw "技能文件不存在: $skillSrc" }

if (-not (Test-Path -LiteralPath $agents)) {
    Set-Content -LiteralPath $agents -Value '' -Encoding UTF8
}

$original = Get-Content -LiteralPath $agents -Raw -Encoding UTF8
if ($original -notmatch [regex]::Escape($marker)) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = "$agents.bak-$stamp"
    Copy-Item -LiteralPath $agents -Destination $backup -Force
    Write-Output "BACKUP=$backup"
    $addition = Get-Content -LiteralPath $contract -Raw -Encoding UTF8
    $sep = if ($original.EndsWith("`n")) { "`n" } else { "`n`n" }
    Add-Content -LiteralPath $agents -Value ($sep + $addition) -Encoding UTF8
    Write-Output "AGENTS_UPDATED=$agents"
} else {
    Write-Output "AGENTS_ALREADY_PATCHED=$agents"
}

New-Item -ItemType Directory -Force -Path $skillDir | Out-Null
Copy-Item -LiteralPath $skillSrc -Destination $skillDst -Force
Write-Output "SKILL_INSTALLED=$skillDst"
Write-Output 'NEXT=在 Codex 桌面端新建聊天并选中目标项目，然后发送含 Trigger 词的指令。'
