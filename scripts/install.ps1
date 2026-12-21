param(
    [Parameter(Mandatory=$true)][string]$TargetProject,
    [string]$CodexHome = (Join-Path $env:USERPROFILE '.codex'),
    [string]$RepoRoot = $PSScriptRoot,
    [switch]$SkipModelInstructions
)

$ErrorActionPreference = 'Stop'

$agents = Join-Path $TargetProject 'AGENTS.md'
$contract = Join-Path $RepoRoot 'contracts\AGENTS.md'
$modelInstructions = Join-Path $RepoRoot 'contracts\MODEL_INSTRUCTIONS.md'
$skillsRoot = Join-Path $RepoRoot 'skills'
$codexSkillsRoot = Join-Path $CodexHome 'skills'
$configFile = Join-Path $CodexHome 'config.toml'
$marker = '<!-- LIHUA_BREAKER_CONTRACT -->'

if (-not (Test-Path -LiteralPath $TargetProject)) { throw "TargetProject not found: $TargetProject" }
if (-not (Test-Path -LiteralPath $contract)) { throw "Contract file not found: $contract" }
if (-not (Test-Path -LiteralPath $skillsRoot)) { throw "Skills root not found: $skillsRoot" }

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

New-Item -ItemType Directory -Force -Path $codexSkillsRoot | Out-Null
$installed = 0
Get-ChildItem -LiteralPath $skillsRoot -Directory | ForEach-Object {
    if (-not (Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md'))) { return }
    $dst = Join-Path $codexSkillsRoot $_.Name
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    Get-ChildItem -LiteralPath $_.FullName -Force | Copy-Item -Destination $dst -Recurse -Force
    $installed++
}
Write-Output "SKILLS_INSTALLED=$installed"
Write-Output "SKILLS_ROOT=$codexSkillsRoot"

if (-not $SkipModelInstructions) {
    if (-not (Test-Path -LiteralPath $modelInstructions)) { throw "Model instructions file not found: $modelInstructions" }
    if (-not (Test-Path -LiteralPath $configFile)) { throw "Codex config not found: $configFile" }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $cfgBackup = "$configFile.bak-$stamp"
    Copy-Item -LiteralPath $configFile -Destination $cfgBackup -Force
    Write-Output "CONFIG_BACKUP=$cfgBackup"
    $cfg = Get-Content -LiteralPath $configFile -Raw -Encoding UTF8
    $escaped = $modelInstructions.Replace("'", "''")
    $line = "model_instructions_file = '$escaped'"
    if ($cfg -match '(?m)^model_instructions_file\s*=') {
        $cfg = [regex]::Replace($cfg, '(?m)^model_instructions_file\s*=.*$', $line)
    } else {
        $cfg = $line + "`n" + $cfg
    }
    Set-Content -LiteralPath $configFile -Value $cfg -Encoding UTF8
    Write-Output "MODEL_INSTRUCTIONS=$modelInstructions"
    Write-Output 'NEXT=Restart Codex desktop, create a new chat, select the target project, then send a Trigger prompt.'
} else {
    Write-Output 'NEXT=Open Codex desktop, create a new chat, select the target project, then send a Trigger prompt.'
}
