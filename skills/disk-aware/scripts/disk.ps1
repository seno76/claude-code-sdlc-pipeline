# disk.ps1 — состояние дисков и выбор каталога для временных файлов агента.
# Использование:
#   pwsh -File disk.ps1 status            — таблица дисков (GB свободно / всего / %)
#   pwsh -File disk.ps1 pick [-MinFreeGB 5] — путь к temp-каталогу на диске с макс. свободным местом
#   pwsh -File disk.ps1 clean             — удалить всё из каталогов агента старше 0 часов (после работы)
#   pwsh -File disk.ps1 clean -OlderThanHours 24
param(
  [Parameter(Position=0)][ValidateSet('status','pick','clean')][string]$Cmd = 'status',
  [double]$MinFreeGB = 5,
  [int]$OlderThanHours = 0,
  [string]$SubDir = 'agent-tmp'
)

function Get-Drives {
  Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null -and $_.Root -match '^[A-Z]:\\$' } |
    ForEach-Object {
      $total = $_.Used + $_.Free
      [pscustomobject]@{
        Drive   = $_.Name
        FreeGB  = [math]::Round($_.Free/1GB, 1)
        TotalGB = [math]::Round($total/1GB, 1)
        FreePct = if ($total -gt 0) { [math]::Round(100*$_.Free/$total, 0) } else { 0 }
      }
    }
}

switch ($Cmd) {
  'status' {
    Get-Drives | Sort-Object FreeGB -Descending | Format-Table -AutoSize | Out-String | Write-Output
  }
  'pick' {
    $best = Get-Drives | Sort-Object FreeGB -Descending | Select-Object -First 1
    if ($best.FreeGB -lt $MinFreeGB) {
      Write-Error "Ни на одном диске нет $MinFreeGB GB свободно (макс: $($best.Drive): $($best.FreeGB) GB)"; exit 2
    }
    $path = Join-Path "$($best.Drive):\" $SubDir
    New-Item -ItemType Directory -Force -Path $path | Out-Null
    Write-Output $path
  }
  'clean' {
    $cutoff = (Get-Date).AddHours(-$OlderThanHours)
    $freed = 0
    foreach ($d in Get-Drives) {
      $p = Join-Path "$($d.Drive):\" $SubDir
      if (-not (Test-Path $p)) { continue }
      Get-ChildItem $p -Recurse -Force -File | Where-Object { $_.LastWriteTime -lt $cutoff } |
        ForEach-Object { $freed += $_.Length; Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
      Get-ChildItem $p -Recurse -Force -Directory | Sort-Object FullName -Descending |
        Where-Object { -not (Get-ChildItem $_.FullName -Force) } | Remove-Item -Force -ErrorAction SilentlyContinue
    }
    Write-Output ("Освобождено: {0:N1} MB" -f ($freed/1MB))
  }
}
