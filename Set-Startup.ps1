param([Parameter(Mandatory)][ValidateSet('Enable','Disable')][string]$Action)
$ErrorActionPreference = 'Stop'
$folder = [Environment]::GetFolderPath([Environment+SpecialFolder]::Startup)
$link = Join-Path $folder 'ZCODE.lnk'
if ($Action -eq 'Disable') {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    Write-Host 'ZCODE will no longer start at Windows sign-in.'
    return
}
$target = Join-Path $PSScriptRoot 'Start ZCODE.cmd'
if (-not (Test-Path -LiteralPath $target)) { throw 'ZCODE launcher not found.' }
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = $target
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Save()
Write-Host 'ZCODE is set to start for this Windows account only.'
