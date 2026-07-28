param(
  [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

function Assert-True($cond, $msg) {
  if (-not $cond) { throw "ASSERT: $msg" }
}

$root = Split-Path -Parent $PSScriptRoot
$backendDir = $root
$venvPy = Join-Path $backendDir "venv\Scripts\python.exe"
Assert-True (Test-Path $venvPy) "Backend venv python not found at $venvPy. Run install_dependencies.bat first."

# Create a synthetic test video (20s) with audio using ffmpeg.
$tmpDir = Join-Path $backendDir "temp\smoke"
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
$src = Join-Path $tmpDir "smoke_source.mp4"

Write-Host "[smoke] Generating synthetic video at $src"
& ffmpeg -y `
  -f lavfi -i "testsrc=size=1280x720:rate=30" `
  -f lavfi -i "sine=frequency=440:sample_rate=44100" `
  -t 20 `
  -c:v libx264 -pix_fmt yuv420p -preset ultrafast -crf 28 `
  -c:a aac -b:a 128k `
  $src | Out-Null
Assert-True (Test-Path $src) "Synthetic source video was not created."

Write-Host "[smoke] Starting backend on port $Port"
$p = Start-Process -FilePath $venvPy -ArgumentList @("app/main.py") -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden
try {
  # Wait for health
  $healthUrl = "http://localhost:$Port/api/health"
  $ok = $false
  for ($i=0; $i -lt 50; $i++) {
    try {
      $r = & curl.exe -s $healthUrl
      if ($LASTEXITCODE -eq 0 -and $r -match "healthy") { $ok = $true; break }
    } catch {}
    Start-Sleep -Milliseconds 250
  }
  Assert-True $ok "Backend did not become healthy at $healthUrl"

  Write-Host "[smoke] Suggesting clips (preview timeline)"
  $suggestJson = & curl.exe -s `
    -X POST "http://localhost:$Port/api/suggest-clips/" `
    -F "file=@$src" `
    -F "auto_clip_count=3" `
    -F "auto_clip_len_s=12"
  $suggest = $suggestJson | ConvertFrom-Json
  Assert-True ($suggest.preview_id) "suggest-clips did not return preview_id"
  Assert-True ($suggest.clips.Count -ge 1) "suggest-clips returned no clips"

  $previewId = [string]$suggest.preview_id
  Write-Host "[smoke] Rendering preview mp4 for clip 0 (preview_id=$previewId)"
  $previewOut = Join-Path $tmpDir "preview0.mp4"
  if (Test-Path $previewOut) { Remove-Item -Force $previewOut }
  & curl.exe -s -o $previewOut "http://localhost:$Port/api/preview/$previewId/0?reframe_mode=ai_auto"
  Assert-True (Test-Path $previewOut) "preview mp4 was not written"
  Assert-True ((Get-Item $previewOut).Length -gt 10000) "preview mp4 looks too small"

  Write-Host "[smoke] Generating clips (auto_mode=true, no manual segments)"
  $genJson = & curl.exe -s `
    -X POST "http://localhost:$Port/api/generate-clips/" `
    -F "file=@$src" `
    -F "auto_mode=true" `
    -F "clips=[]" `
    -F "subtitle_style=bold_yellow" `
    -F "reframe_mode=ai_auto" `
    -F "auto_clip_count=2" `
    -F "auto_clip_len_s=10"
  $gen = $genJson | ConvertFrom-Json
  Assert-True ($gen.task_id) "generate-clips did not return task_id"

  $taskId = [string]$gen.task_id
  $statusUrl = "http://localhost:$Port/api/status/$taskId"
  $done = $false
  $failed = $false
  for ($i=0; $i -lt 400; $i++) {
    $stJson = & curl.exe -s $statusUrl
    $st = $stJson | ConvertFrom-Json
    if ($st.status -eq "failed") { $failed = $true; break }
    if ($st.status -eq "completed" -or [int]$st.progress -ge 100) { $done = $true; break }
    Start-Sleep -Milliseconds 500
  }
  Assert-True (-not $failed) "job failed. Check backend console logs."
  Assert-True $done "job did not complete in time"

  Write-Host "[smoke] Verifying results endpoint"
  $resultsJson = & curl.exe -s "http://localhost:$Port/api/results"
  $results = $resultsJson | ConvertFrom-Json
  Assert-True ($results.results.Count -ge 1) "No result clips found"

  Write-Host "[smoke] OK"
} finally {
  if ($p -and -not $p.HasExited) {
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
  }
}

