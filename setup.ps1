# One-time setup. Run from the project folder:  powershell -ExecutionPolicy Bypass -File setup.ps1
param([switch]$Clone, [switch]$Autostart)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# --- live mode venv ---
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\pip install -r requirements.txt

# --- Piper English voice (~60 MB, one-time download) ---
New-Item -ItemType Directory -Force models | Out-Null
$base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
foreach ($f in "en_US-lessac-medium.onnx", "en_US-lessac-medium.onnx.json") {
    if (-not (Test-Path "models\$f")) { Invoke-WebRequest "$base/$f" -OutFile "models\$f" }
}
New-Item -ItemType Directory -Force recordings, voice_samples | Out-Null

# --- optional: voice-clone venv (Python 3.11 required) ---
if ($Clone) {
    py -3.11 -m venv .venv-clone
    .\.venv-clone\Scripts\pip install -r requirements-clone.txt
}

# --- optional: start watcher at login (hidden, no console window) ---
if ($Autostart) {
    $py = (Resolve-Path .\.venv\Scripts\pythonw.exe).Path
    $act = New-ScheduledTaskAction -Execute $py -Argument "-m app.watcher" -WorkingDirectory $PSScriptRoot
    $trg = New-ScheduledTaskTrigger -AtLogOn
    Register-ScheduledTask -TaskName "Urdu2EnWatcher" -Action $act -Trigger $trg -Force | Out-Null
    Write-Host "Autostart registered (task: Urdu2EnWatcher)."
}
Write-Host "Done. Next: install VB-Cable, then  .\.venv\Scripts\python -m app.devices"
