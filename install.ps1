# Copies the project part of the pipeline into a target project (Windows PowerShell 5.1+ / PowerShell 7).
# Existing files are kept unless -Force is given.
# Usage: powershell -ExecutionPolicy Bypass -File install.ps1 [-Target <dir>] [-Force]
param([string]$Target = ".", [switch]$Force)
$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "kit"
New-Item -ItemType Directory -Force -Path $Target | Out-Null
$Target = (Resolve-Path $Target).Path
$copied = 0; $kept = 0
Get-ChildItem -Path $src -Recurse -File -Force | Where-Object { $_.FullName -notmatch '__pycache__' -and $_.FullName -notmatch '[\\/]scripts[\\/]tests[\\/]' -and $_.Extension -ne '.pyc' } | ForEach-Object {
  $rel = $_.FullName.Substring($src.Length + 1)
  if ($rel -like "stack-profile-example*") { $rel = ".claude\skills\stack-profile" + $rel.Substring("stack-profile-example".Length) }
  $dst = Join-Path $Target $rel
  if ((Test-Path $dst) -and -not $Force) { $kept++; return }
  New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
  Copy-Item $_.FullName $dst -Force; $copied++
}
foreach ($d in "docs\decisions","docs\changes","docs\02-epics","docs\02-stories","docs\ux","tasks") {
  New-Item -ItemType Directory -Force -Path (Join-Path $Target $d) | Out-Null
}
Write-Host "sdlc-pipeline kit -> ${Target}: copied $copied, kept $kept existing (use -Force to overwrite)"
Write-Host "Next: in Claude Code run /sdlc-pipeline:pipeline <your product idea>"
