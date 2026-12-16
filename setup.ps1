# Gets a laptop ready for the Forge clip studio. Run it in PowerShell from this folder, on the internet:
#   powershell -ExecutionPolicy Bypass -File setup.ps1            what the studio must have
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Voice     also: his voice in front of the instruments (about 1.5 GB)
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -Words     also: captions that land exactly on the word (about 2 GB)
# It is safe to run again: what is already there is left alone.
param([switch]$Voice, [switch]$Words)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Has($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Must($what) { if ($LASTEXITCODE -ne 0) { throw "$what did not work. Check the internet, then run this again." } }

if (-not (Has python)) { winget install --id Python.Python.3.14 -e; Write-Host 'Python is installed. Close this window, open a new one and run this again.'; exit }
if (-not (Has ffmpeg)) { winget install --id Gyan.FFmpeg -e; Write-Host 'ffmpeg is installed. Close this window, open a new one and run this again.'; exit }
python -c "import cv2, numpy, PIL, faster_whisper, yt_dlp" 2>$null
if ($LASTEXITCODE -ne 0) { python -m pip install -r requirements.txt; Must 'Installing the Python parts' }

$tools = Join-Path $HOME '.cache\video-editor'
function Make-Room($name) {                                        # these two need Python 3.12 of their own
    $py = Join-Path $tools "$name\Scripts\python.exe"
    if (-not (Test-Path $py)) {
        py -3.12 -c "pass" 2>$null
        if ($LASTEXITCODE -ne 0) { winget install --id Python.Python.3.12 -e }
        py -3.12 -m venv (Join-Path $tools $name); Must 'Making a place for the tool'
    }
    $py
}
if ($Voice) {
    $py = Make-Room 'clearvoice-venv'
    $place = Join-Path $HOME '.cache\forge-voice'; $model = Join-Path $place 'htdemucs.th'
    New-Item -ItemType Directory -Force $place | Out-Null
    & $py -c "import torch, numpy" 2>$null
    if ($LASTEXITCODE -ne 0) { & $py -m pip install "numpy<2" torch torchaudio --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple; Must 'Installing the voice tool' }
    if (-not (Test-Path (Join-Path $place 'lib\demucs'))) {
        & $py -m pip install --target (Join-Path $place 'lib') --no-deps demucs==4.0.1 dora-search==0.1.13 einops julius omegaconf openunmix==1.3.0 PyYAML retrying tqdm treetable antlr4-python3-runtime==4.9.3; Must 'Installing the voice tool'
    }
    if (-not (Test-Path $model)) {
        Invoke-WebRequest 'https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th' -OutFile "$model.part"
        if ((Get-FileHash "$model.part" -Algorithm SHA256).Hash -ne '8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4') { Remove-Item "$model.part"; throw 'The voice file did not arrive whole. Run this again.' }
        Move-Item "$model.part" $model
    }
}
if ($Words) {
    $py = Make-Room 'whisperx-venv'
    & $py -c "import whisperx" 2>$null
    if ($LASTEXITCODE -ne 0) { & $py -m pip install whisperx==3.8.6 torch==2.8.0 torchaudio==2.8.0 --extra-index-url https://download.pytorch.org/whl/cpu; Must 'Installing the word timer' }
}
Write-Host "`nThis laptop:`n"
python scripts\doctor.py
