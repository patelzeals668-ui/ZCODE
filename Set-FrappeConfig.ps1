$ErrorActionPreference = 'Stop'
$local = Join-Path $env:LOCALAPPDATA 'ZCODE'
$file = Join-Path $local 'frappe-hr.json'
if (Test-Path -LiteralPath $file) {
    if ((Read-Host 'Type REPLACE to overwrite the existing Frappe configuration') -cne 'REPLACE') { return }
}
$site = (Read-Host 'Frappe URL (example http://hrms.localhost:8000)').Trim()
$key = Read-Host 'Dedicated Frappe user API key' -AsSecureString
$secret = Read-Host 'Dedicated Frappe user API secret' -AsSecureString
function Reveal($value) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($value)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
$cfg = @{site=$site; api_key=(Reveal $key); api_secret=(Reveal $secret)}
if ($cfg.api_key -cnotmatch '^[A-Za-z0-9_-]{8,120}$' -or $cfg.api_secret -cnotmatch '^[A-Za-z0-9_-]{8,120}$') {
    throw 'Invalid API key or secret format. No configuration was written.'
}
New-Item -ItemType Directory -Path $local -Force | Out-Null
$cfg | ConvertTo-Json | Set-Content -LiteralPath $file -Encoding UTF8
Write-Host 'Saved in your Windows user profile outside Git. Do not share the configuration file.'
