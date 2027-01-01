# Reomo edition: one-file setup for Windows 10/11. Safe to run again: finished steps are skipped.
#   -Check   only say what is missing; install nothing
#   -Yes     don't ask before installing
param([switch]$Check, [switch]$Yes)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$model = 'qwen3.5:2b'

function Write-Step($text) { Write-Host "`n>> $text" -ForegroundColor Cyan }
function Write-Good($text) { Write-Host "   OK  $text" -ForegroundColor Green }
function Update-Path {
  # Programs installed a moment ago are not on this window's PATH yet
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
    [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:Path
}
function Test-Tool($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Test-Node {
  if (-not (Test-Tool node)) { return $false }
  try { return [version]((& node --version).TrimStart('v')) -ge [version]'22.22.0' } catch { return $false }
}
function Invoke-Checked($what, [scriptblock]$command) {
  & $command
  if ($LASTEXITCODE -ne 0) { throw "$what failed (code $LASTEXITCODE)." }
}

Write-Host "`nUltron - Reomo edition" -ForegroundColor White
Write-Host "Free, runs on your PC, no account and no key needed."

$tools = @(
  @{ Name = 'uv (Python)';        Id = 'astral-sh.uv';       Have = { Test-Tool uv } },
  @{ Name = 'Node.js';            Id = 'OpenJS.NodeJS.LTS';  Have = { Test-Node } },
  @{ Name = 'Ollama (local AI)';  Id = 'Ollama.Ollama';      Have = { Test-Tool ollama } }
)
Update-Path
Write-Step 'Checking what this PC already has'
$missing = @()
foreach ($t in $tools) {
  if (& $t.Have) { Write-Good $t.Name } else { Write-Host "   --  $($t.Name) is missing" -ForegroundColor Yellow; $missing += $t }
}
$free = [math]::Round((Get-PSDrive ($root.Substring(0, 1))).Free / 1GB)
Write-Host "   Free disk space: $free GB (about 10 GB is needed)"
if ($Check) { exit 0 }
if ($free -lt 10) { Write-Host 'There is not enough free disk space.' -ForegroundColor Red; exit 1 }

try {
  if ($missing.Count) {
    if (-not (Test-Tool winget)) { throw 'winget is missing. Install "App Installer" from the Microsoft Store, then run this again.' }
    if (-not $Yes) {
      $answer = Read-Host "`nInstall $(($missing | ForEach-Object { $_.Name }) -join ', ') from the official winget source? (y/n)"
      if ($answer -notmatch '^\s*y') { throw 'Nothing was installed.' }
    }
    foreach ($t in $missing) {
      Write-Step "Installing $($t.Name)"
      & winget install --id $t.Id --exact --source winget --accept-source-agreements --accept-package-agreements
      Update-Path
      if (-not (& $t.Have)) { throw "$($t.Name) isn't ready. If it was just installed, close this window and run Easy Setup again." }
      Write-Good $t.Name
    }
  }

  Write-Step "Installing Ultron's own parts (the longest step)"
  Invoke-Checked 'The Python install' { uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser }
  Push-Location frontend
  try { Invoke-Checked 'The window install' { & npx.cmd -y npm@11.19.0 install --no-audit --no-fund } } finally { Pop-Location }
  Write-Good 'Ultron'

  Write-Step "Getting the local AI ($model, about 2.7 GB)"
  try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 4 | Out-Null }
  catch {
    Start-Process ollama -ArgumentList 'serve' -WindowStyle Hidden
    Start-Sleep -Seconds 5
  }
  Invoke-Checked 'The AI download' { ollama pull $model }

  $keys = Join-Path $HOME '.openjarvis\cloud-keys.env'
  if (Test-Path $keys) { Write-Good 'Kept your existing settings' }
  else {
    New-Item -ItemType Directory -Force (Split-Path $keys) | Out-Null
    $lines = @(
      '# Ultron thinks with the AI on this PC. To use a cloud AI: "Start Ultron.cmd" --setup',
      'OLLAMA_HOST=http://127.0.0.1:11434',
      'OMNIROUTE_URL=http://127.0.0.1:11434',
      "ULTRON_CLOUD_MODEL=$model",
      "ULTRON_BRAIN_MODEL=$model",
      "OMNIROUTE_LOCAL_FALLBACK=$model",
      "ULTRON_VISION_MODEL=$model"
    )
    [IO.File]::WriteAllLines($keys, $lines)   # no byte-order mark
    Write-Good 'Set to use the AI on this PC'
  }

  Write-Step 'Loading the AI for the first time (a minute or three, once)'
  $body = @{ model = $model; stream = $false; think = $false; keep_alive = '30m'
    messages = @(@{ role = 'user'; content = 'hi' }); options = @{ num_predict = 2; num_ctx = 8192 } } | ConvertTo-Json -Depth 4
  try { Invoke-RestMethod 'http://127.0.0.1:11434/api/chat' -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 400 | Out-Null; Write-Good 'Ready' }
  catch { Write-Host '   It is still loading; the first answer will be slow.' -ForegroundColor Yellow }

  Write-Host "`nDone. Starting Ultron." -ForegroundColor Green
  Write-Host 'Hold Ctrl+Space and talk, or say: "Ultron, suit up."'
  & cmd /c '"Start Ultron.cmd"'
  exit 0
} catch {
  Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
  exit 1
}
