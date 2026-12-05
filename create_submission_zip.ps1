# Submission Zip Packager (excludes node_modules, .venv, __pycache__, .env, and build artifacts)
param(
    [string]$ZipName = "PRN_Name.zip"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ParentDir = Split-Path -Parent $ProjectRoot
$OutputZip = Join-Path $ParentDir $ZipName

if (Test-Path $OutputZip) {
    Remove-Item $OutputZip -Force
}

$StagingDir = Join-Path $env:TEMP ("dr_console_stage_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $StagingDir | Out-Null
$TargetDir = Join-Path $StagingDir "ai-disaster-recovery-console"

# Copy project excluding node_modules, .venv, dist, caches, .env, and zip files
$ExcludeDirs = @("node_modules", ".venv", "venv", "dist", "__pycache__", ".pytest_cache", ".vite")
$ExcludeFiles = @(".env", "*.zip")

robocopy $ProjectRoot $TargetDir /E /XD $ExcludeDirs /XF $ExcludeFiles /NFL /NDL /NJH /NJS /NC /NS | Out-Null

Compress-Archive -Path $TargetDir -DestinationPath $OutputZip -Force
Remove-Item $StagingDir -Recurse -Force

Write-Host "Created clean submission archive: $OutputZip"
