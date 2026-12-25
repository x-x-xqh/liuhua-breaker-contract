param(
    [string]$DshSkillsRoot = (Join-Path $env:USERPROFILE '.dsh\fujiang-skills'),
    [string]$RepoRoot = (Join-Path $PSScriptRoot '..')
)

$ErrorActionPreference = 'Stop'

$aboutSrc = Join-Path $DshSkillsRoot 'aboutsecurity\skills'
$reaSrc = Join-Path $DshSkillsRoot 'rea\node_modules\rea-agents'
$skillsDst = Join-Path $RepoRoot 'skills'
$reaDst = Join-Path $RepoRoot 'dsh-skills\rea'

if (-not (Test-Path -LiteralPath $aboutSrc)) { throw "AboutSecurity skills not found: $aboutSrc" }
if (-not (Test-Path -LiteralPath $reaSrc)) { throw "REA package not found: $reaSrc" }

New-Item -ItemType Directory -Force -Path $skillsDst | Out-Null
New-Item -ItemType Directory -Force -Path $reaDst | Out-Null

$custom = @('apk-license-patch','app-server-crypto-reverse','game-cheat','licensed-client-crack','server-command-hijack','software-replica')
$copied = 0
$overlap = 0
$added = 0
$before = @(Get-ChildItem -LiteralPath $skillsDst -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') } | ForEach-Object { $_.Name })

Get-ChildItem -LiteralPath $aboutSrc -Recurse -File -Filter 'SKILL.md' | ForEach-Object {
    $name = $_.Directory.Name
    $dst = Join-Path $skillsDst $name
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    if ($before -contains $name) { $overlap++ } else { $added++ }
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dst 'SKILL.md') -Force
    $copied++
}

$reaSkillDst = Join-Path $skillsDst 'fujiang-rea-reverse-engineer-anything'
New-Item -ItemType Directory -Force -Path $reaSkillDst | Out-Null
Copy-Item -LiteralPath (Join-Path $reaSrc 'skills\reverse-engineer-anything\SKILL.md') -Destination (Join-Path $reaSkillDst 'SKILL.md') -Force
Copy-Item -LiteralPath (Join-Path $reaSrc 'skills\reverse-engineer-anything\SKILL.md') -Destination (Join-Path $reaDst 'SKILL.md') -Force
Copy-Item -LiteralPath (Join-Path $reaSrc 'mcp.json') -Destination (Join-Path $reaDst 'mcp.json') -Force
Copy-Item -LiteralPath (Join-Path $reaSrc '.codex-plugin\mcp.json') -Destination (Join-Path $reaDst 'codex-plugin-mcp.json') -Force
Copy-Item -LiteralPath (Join-Path $reaSrc '.codex-plugin\plugin.json') -Destination (Join-Path $reaDst 'plugin.json') -Force

$pkg = Get-Content -LiteralPath (Join-Path $reaSrc 'package.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$version = @{
    name = 'rea-agents'
    version = $pkg.version
    upstream = 'https://github.com/morluto/rea'
    mcpName = $pkg.mcpName
    tool_count = 288
    license = $pkg.license
}
$version | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $reaDst 'VERSION.json') -Encoding UTF8

$after = @(Get-ChildItem -LiteralPath $skillsDst -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') } | ForEach-Object { $_.Name })
Write-Output "ABOUTSECURITY_COPIED=$copied overlap=$overlap added=$added"
Write-Output "REA_VERSION=$($pkg.version)"
Write-Output "SKILLS_TOTAL=$($after.Count)"
Write-Output "CUSTOM_KEPT=$(($custom | Where-Object { $_ -in $after }).Count)"
Write-Output 'NEXT=Review git diff, regenerate skills/INDEX.md, then commit and push.'
