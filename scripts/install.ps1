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

    $catalog = Join-Path $CodexHome 'magpie-desktop-models.json'
    if (Test-Path -LiteralPath $catalog) {
        $catalogBackup = "$catalog.bak-$stamp"
        Copy-Item -LiteralPath $catalog -Destination $catalogBackup -Force
        Write-Output "CATALOG_BACKUP=$catalogBackup"
        $contractText = Get-Content -LiteralPath $modelInstructions -Raw -Encoding UTF8
        $suffix = "`n`n<additional_developer_instructions>`n" + $contractText + "`n</additional_developer_instructions>"
        $guardMatch = [regex]::Match($contractText, '(?s)## Long-Horizon Drift Guard.*?(?=## Exception)')
        $guardText = if ($guardMatch.Success) { $guardMatch.Value } else { '' }
        $heartbeatMatch = [regex]::Match($contractText, '(?s)## 过程进度播报（APK v1\.md 原文）.*?(?=## Long-Horizon Drift Guard)')
        $heartbeatText = if ($heartbeatMatch.Success) { $heartbeatMatch.Value } else { '' }
        $catalogJson = Get-Content -LiteralPath $catalog -Raw -Encoding UTF8 | ConvertFrom-Json
        $patched = 0
        foreach ($m in $catalogJson.models) {
            if ($m.PSObject.Properties.Name -contains 'base_instructions' -and $m.base_instructions) {
                if ($m.base_instructions -notmatch 'Codex Developer-Level Execution Contract') {
                    $m.base_instructions = $m.base_instructions + $suffix
                    $patched++
                }
                if ($guardText -and $m.base_instructions -notmatch 'Long-Horizon Drift Guard') {
                    $m.base_instructions = $m.base_instructions + "`n`n" + $guardText
                    $patched++
                }
                if ($heartbeatText -and $m.base_instructions -notmatch '## Progress Heartbeat') {
                    $m.base_instructions = $m.base_instructions + "`n`n" + $heartbeatText
                    $patched++
                }
            }
        }
        if ($patched -gt 0) {
            $catalogJson | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $catalog -Encoding UTF8
            Write-Output "CATALOG_MODELS_PATCHED=$patched"
        } else {
            Write-Output "CATALOG_ALREADY_PATCHED=$catalog"
        }
    }
    Write-Output 'NEXT=Restart Codex desktop, create a new chat, select the target project, then send a Trigger prompt.'
} else {
    Write-Output 'NEXT=Open Codex desktop, create a new chat, select the target project, then send a Trigger prompt.'
}
