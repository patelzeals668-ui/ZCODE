param([switch]$Voice, [switch]$Gestures, [switch]$HRBridge)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Assert-Exit([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed with exit code $LASTEXITCODE." }
}

git submodule update --init -- OpenUltron
Assert-Exit 'OpenUltron download'
$expected = 'f54576a7faf7d7307f8eebf756cbeaf3ea203289'
$actual = git -C OpenUltron rev-parse HEAD
Assert-Exit 'OpenUltron revision check'
if ($actual -ne $expected) { throw "OpenUltron is not at the expected revision. No overlay was installed." }

foreach ($name in @('zcode_desktop.py', 'zcode_edit.py', 'zcode_gestures.py', 'zcode_hr.py', 'zcode_hr_ui.py', 'zcode_hr_api.py')) {
    $source = Join-Path $PSScriptRoot "starter\$name"
    $overlay = Join-Path $PSScriptRoot "OpenUltron\src\ultron\$name"
    $tracked = git -C OpenUltron ls-files -- "src/ultron/$name"
    Assert-Exit 'OpenUltron overlay check'
    if ($tracked) { throw "The upstream checkout owns the overlay path $name. Stop and review the pinned revision." }
    if ((Test-Path -LiteralPath $overlay) -and ((Get-FileHash -LiteralPath $overlay).Hash -ne (Get-FileHash -LiteralPath $source).Hash)) {
        $backup = "$overlay.backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $overlay -Destination $backup
    }
    Copy-Item -LiteralPath $source -Destination $overlay -Force
}

if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv }
    elseif (Get-Command python -ErrorAction SilentlyContinue) { python -m venv .venv }
    else { throw 'Install Python 3.11 or 3.12 for Windows (including Tcl/Tk), then try again.' }
    Assert-Exit 'Python virtual environment creation'
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -c "import sys, tkinter; assert sys.version_info[:2] in ((3,11),(3,12),(3,13)), 'Use Python 3.11, 3.12 or 3.13'"
Assert-Exit 'Python and Tkinter check'

$local = Join-Path $env:LOCALAPPDATA 'ZCODE'
New-Item -ItemType Directory -Path $local -Force | Out-Null
foreach ($name in @('projects','tasks')) {
    $dest = Join-Path $local "$name.json"
    if (-not (Test-Path -LiteralPath $dest)) {
        Copy-Item -LiteralPath "$name.example.json" -Destination $dest
    }
}
if ($Voice) {
    & $python -m pip install -r requirements-voice.txt
    Assert-Exit 'Optional voice dependencies'
}
if ($Gestures) {
    git submodule update --init -- HandGestureSoftware
    Assert-Exit 'HandGestureSoftware download'
    $gesturesRevision = git -C HandGestureSoftware rev-parse HEAD
    Assert-Exit 'HandGestureSoftware revision check'
    if ($gesturesRevision -ne '03f010ca01e70ac0e4eb7a25caf02dba4c46742e') {
        throw 'HandGestureSoftware is not at the pinned revision. No dependencies were installed.'
    }
    if (-not (Test-Path -LiteralPath '.venv-gestures\Scripts\python.exe')) {
        & $python -m venv .venv-gestures
        Assert-Exit 'Gesture virtual environment creation'
    }
    $gesturePython = Join-Path $PSScriptRoot '.venv-gestures\Scripts\python.exe'
    & $gesturePython -m pip install -r '.\HandGestureSoftware\requirements.txt'
    Assert-Exit 'HandGestureSoftware dependencies'
    & $gesturePython '.\HandGestureSoftware\scripts\download_model.py'
    Assert-Exit 'Hand model download and checksum verification'
    Write-Host 'Hand Control ready. Camera stays off until you open the tool and press Start.'
}
Write-Host 'Setup complete. Run Set-NvidiaKey.ps1, then open Start ZCODE.cmd.'

if ($HRBridge) {
    & $python -m pip install -r requirements-hr-bridge.txt
    Assert-Exit 'Optional local HR bridge dependencies'
}
