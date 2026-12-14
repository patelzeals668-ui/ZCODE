$ErrorActionPreference = 'Stop'
$local = Join-Path $env:LOCALAPPDATA 'ZCODE'
New-Item -ItemType Directory -Path $local -Force | Out-Null
$path = Join-Path $local 'cloud-keys.env'
if (Test-Path -LiteralPath $path) {
    $answer = Read-Host 'Replace the existing local NVIDIA key? Type REPLACE'
    if ($answer -cne 'REPLACE') { return }
}
$secure = Read-Host 'NVIDIA API key (input is hidden)' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim()
    if ($key -notmatch '^nvapi-[A-Za-z0-9_-]+$') { throw 'Expected a valid NVIDIA key beginning with nvapi-.' }
    [IO.File]::WriteAllText($path, ('NVIDIA_API_KEY=' + $key + [Environment]::NewLine), [Text.UTF8Encoding]::new($false))
} finally {
    Clear-Variable key -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}
Write-Host 'Key saved locally outside Git. Nothing was printed.'
