# Installs the Forge clip studio on a Windows 11 laptop. Double-click "Install on Windows.cmd" beside this file.
# It is safe to run again: what is already there is left alone, and the studio is brought up to date.
param([string]$Root = $HOME)                                       # where "The Forge" goes; only a test gives another place
$ErrorActionPreference = 'Stop'
$repo = Join-Path $Root 'The Forge\projects\forge-clips'
function Stop-Here($why) { Write-Host "`nSTOP: $why" -ForegroundColor Yellow; exit 1 }
function Has($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Read-Path {                                               # a program installed a moment ago is not seen until the PATH is read again
    $env:PATH = (([Environment]::GetEnvironmentVariable('PATH', 'Machine'), [Environment]::GetEnvironmentVariable('PATH', 'User')) -join ';')
}
function Works($name) { try { & $name $(if ($name -eq 'ffmpeg') { '-version' } else { '--version' }) *> $null; $LASTEXITCODE -eq 0 } catch { $false } }

Write-Host "`nThe Forge clip studio`n"
if (-not (Test-Path (Join-Path $PSScriptRoot 'church\church.json'))) { Stop-Here 'The "church" folder is not beside this file. Unpack the whole zip first, then open "Install on Windows.cmd" from the unpacked folder.' }
if ([Environment]::OSVersion.Version.Build -lt 22000) { Stop-Here 'This laptop is not on Windows 11.' }
if (-not (Has winget)) { Stop-Here 'This laptop has no "winget". Open the Microsoft Store, update "App Installer", then open this again.' }
$free = [math]::Floor((Get-PSDrive ($Root.Substring(0, 1))).Free / 1GB)
if ($free -lt 40 -and $Root -eq $HOME -and -not (Test-Path $repo)) { Stop-Here "Only $free GB is free. The studio needs 40 GB. Make room, then open this again." }

Write-Host '1 of 4  The programs it needs'
foreach ($p in @(@('git', 'Git.Git'), @('python', 'Python.Python.3.14'), @('ffmpeg', 'Gyan.FFmpeg'))) {
    if (-not (Works $p[0])) { winget install --id $p[1] -e --accept-source-agreements --accept-package-agreements; Read-Path }
    if (-not (Works $p[0])) { Stop-Here "$($p[0]) is installed, but this window cannot see it yet. Close this window and open ""Install on Windows.cmd"" again." }
}

Write-Host "`n2 of 4  The studio"
if (Test-Path (Join-Path $repo '.git')) {
    git -C $repo pull --ff-only
    if ($LASTEXITCODE -ne 0) { Write-Host 'It could not be brought up to date. The copy that is here is kept as it is.' }
} elseif (Test-Path $repo) { Stop-Here "$repo is there already, but it did not come from GitHub. Rename that folder, then open this again."
} else {
    New-Item -ItemType Directory -Force (Split-Path $repo) | Out-Null
    git clone --sparse https://github.com/onilude-david/forge-clips.git $repo                # the design laptop's old messages are left out
    if ($LASTEXITCODE -ne 0) { Stop-Here 'The studio did not download. Check the internet, then open this again.' }
    git -C $repo sparse-checkout set docs scripts studio tests
}
Copy-Item (Join-Path $PSScriptRoot 'church') $repo -Recurse -Force                            # the church folder: logo, colours, fonts and clip rules

Write-Host "`n3 of 4  The parts that read and cut the video. This is the long one: several gigabytes."
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'setup.ps1') -Voice -Words
if ($LASTEXITCODE -ne 0) { Stop-Here 'That stopped before the end. Check the internet, then open this again: it carries on from where it was.' }

Write-Host "`n4 of 4  A shortcut on the Desktop"
if ($Root -eq $HOME) {
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Forge clip studio.lnk'))
    $s.TargetPath = Join-Path $repo 'Start the studio.cmd'; $s.WorkingDirectory = $repo; $s.Save()
}
Write-Host "`nDone. Open ""Forge clip studio"" on the Desktop."
if (-not (Has claude)) {
    Write-Host "`nOne thing is left for you. Claude suggests the moments and writes the post text; without it the studio finds moments by sound."
    Write-Host 'It needs a paid Claude plan. In PowerShell:  irm https://claude.ai/install.ps1 | iex   then type  claude  and sign in.'
}
