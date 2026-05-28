param(
    [string]$SourceRoot = "$HOME\.openclaw\skills",
    [string]$MxApiKey = ""
)

$ErrorActionPreference = "Stop"

$skillNames = @("mx-data", "mx-search", "mx-xuangu", "mx-zixuan", "mx-moni")
$targets = @(
    "$HOME\.openclaw\skills",
    "$HOME\.claude\skills",
    "$HOME\.codex\skills"
)

function Copy-MxSkill {
    param(
        [string]$SkillName,
        [string]$FromRoot,
        [string]$ToRoot
    )
    $src = Join-Path $FromRoot $SkillName
    if (-not (Test-Path $src)) {
        throw "Missing source skill: $src"
    }
    $dst = Join-Path $ToRoot $SkillName
    $srcResolved = (Resolve-Path -LiteralPath $src).Path
    $dstParent = Split-Path -Parent $dst
    if (-not (Test-Path $dstParent)) {
        New-Item -ItemType Directory -Force -Path $dstParent | Out-Null
    }
    if (Test-Path $dst) {
        $dstResolved = (Resolve-Path -LiteralPath $dst).Path
        if ($srcResolved -eq $dstResolved) {
            Write-Output "SKIP $SkillName already in $ToRoot"
            return
        }
    }
    New-Item -ItemType Directory -Force -Path $ToRoot | Out-Null
    if (Test-Path $dst) {
        Remove-Item -Recurse -Force -LiteralPath $dst
    }
    Copy-Item -Recurse -Force -Path $src -Destination $dst
    Write-Output "OK  $SkillName -> $ToRoot"
}

foreach ($targetRoot in $targets) {
    foreach ($skill in $skillNames) {
        Copy-MxSkill -SkillName $skill -FromRoot $SourceRoot -ToRoot $targetRoot
    }
}

if ($MxApiKey -and $MxApiKey.Trim().Length -gt 0) {
    [Environment]::SetEnvironmentVariable("MX_APIKEY", $MxApiKey.Trim(), "User")
    $env:MX_APIKEY = $MxApiKey.Trim()
    Write-Output "MX_APIKEY set to User environment."
} else {
    Write-Output "MX_APIKEY unchanged (pass -MxApiKey to set it)."
}

Write-Output ""
Write-Output "Done. Restart Codex / Claude Code / OpenClaw session to reload skills."
