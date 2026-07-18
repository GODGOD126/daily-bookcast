[CmdletBinding()]
param(
    [string]$DestinationRoot = $(
        if ($env:CODEX_HOME) {
            Join-Path $env:CODEX_HOME 'skills'
        }
        else {
            Join-Path $HOME '.codex\skills'
        }
    )
)

$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$source = Join-Path $projectRoot 'skills\daily-bookcast'
$destination = Join-Path $DestinationRoot 'daily-bookcast'

if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md'))) {
    throw "Skill source is incomplete: $source"
}

New-Item -ItemType Directory -Path $destination -Force | Out-Null

Get-ChildItem -LiteralPath $source -Recurse -File |
    Where-Object { $_.FullName -notmatch '[\\/]__pycache__[\\/]' -and $_.Extension -ne '.pyc' } |
    ForEach-Object {
        $relative = [System.IO.Path]::GetRelativePath($source, $_.FullName)
        $target = Join-Path $destination $relative
        $targetDirectory = Split-Path -Parent $target
        New-Item -ItemType Directory -Path $targetDirectory -Force | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $target -Force
    }

Write-Output $destination
