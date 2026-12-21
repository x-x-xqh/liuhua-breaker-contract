param(
    [string]$CodexHome = (Join-Path $env:USERPROFILE '.codex'),
    [string]$RepoRoot = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'

$configFile = Join-Path $CodexHome 'config.toml'
$instructions = Join-Path $RepoRoot 'contracts\MODEL_INSTRUCTIONS_MELON_CAPTURED.md'
$melonSkills = Join-Path $RepoRoot 'melon-skills'
$codexSkills = Join-Path $CodexHome 'skills'

if (-not (Test-Path -LiteralPath $configFile)) { throw "Codex config not found: $configFile" }
if (-not (Test-Path -LiteralPath $instructions)) { throw "Melon instructions not found: $instructions" }
if (-not (Test-Path -LiteralPath $melonSkills)) { throw "Melon skills root not found: $melonSkills" }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$cfgBackup = "$configFile.bak-melon-$stamp"
Copy-Item -LiteralPath $configFile -Destination $cfgBackup -Force
Write-Output "CONFIG_BACKUP=$cfgBackup"

$cfg = Get-Content -LiteralPath $configFile -Raw -Encoding UTF8
$escaped = $instructions.Replace("'", "''")
$line = "model_instructions_file = '$escaped'"
if ($cfg -match '(?m)^model_instructions_file\s*=') {
    $cfg = [regex]::Replace($cfg, '(?m)^model_instructions_file\s*=.*$', $line)
} else {
    $cfg = $line + "`n" + $cfg
}
Set-Content -LiteralPath $configFile -Value $cfg -Encoding UTF8
Write-Output "MODEL_INSTRUCTIONS=$instructions"

New-Item -ItemType Directory -Force -Path $codexSkills | Out-Null
$installed = 0
Get-ChildItem -LiteralPath $melonSkills -Directory | ForEach-Object {
    if (-not (Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md'))) { return }
    $dst = Join-Path $codexSkills $_.Name
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    Get-ChildItem -LiteralPath $_.FullName -Force | Copy-Item -Destination $dst -Recurse -Force
    $installed++
}
Write-Output "MELON_SKILLS_INSTALLED=$installed"
Write-Output 'NEXT=Restart Codex desktop, create a new chat, select the target project, then send a Trigger prompt.'
