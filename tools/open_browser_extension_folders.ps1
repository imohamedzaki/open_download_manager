$Root = Split-Path -Parent $PSScriptRoot
Write-Host "Open Download Manager - Browser Integration" -ForegroundColor Cyan
Write-Host ""
Write-Host "Chromium / Edge extension folder:"
Write-Host (Join-Path $Root "browser-extension\chromium")
Write-Host ""
Write-Host "Firefox extension folder:"
Write-Host (Join-Path $Root "browser-extension\firefox")
Start-Process explorer.exe (Join-Path $Root "browser-extension")
