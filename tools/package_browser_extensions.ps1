$Root = Split-Path -Parent $PSScriptRoot
$ExtDir = Join-Path $Root "browser-extension"

$Targets = @(
    @{ Name = "chromium"; Zip = "odm_chromium_edge_extension.zip" },
    @{ Name = "firefox";  Zip = "odm_firefox_extension.zip" }
)

# Older packaging runs left an extracted copy beside the archive. It is not a
# source directory and causes users to receive both a folder and a zip.
$LegacyPackageDir = Join-Path $ExtDir "odm_chromium_edge_extension"
if (Test-Path $LegacyPackageDir) {
    Remove-Item -LiteralPath $LegacyPackageDir -Recurse -Force
}

Write-Host "Open Download Manager - Packaging browser extensions" -ForegroundColor Cyan

foreach ($Target in $Targets) {
    $SourceDir = Join-Path $ExtDir $Target.Name
    $ZipPath = Join-Path $ExtDir $Target.Zip

    if (-not (Test-Path $SourceDir)) {
        Write-Warning "Skipping $($Target.Name): folder not found at $SourceDir"
        continue
    }

    if (Test-Path $ZipPath) {
        Remove-Item $ZipPath -Force
    }

    # Zip the folder's contents (not the folder itself) so the archive
    # root matches what browsers expect when loading an unpacked/packed
    # extension (manifest.json at the archive root).
    $Items = Get-ChildItem -Path $SourceDir -Force
    Compress-Archive -Path $Items.FullName -DestinationPath $ZipPath -CompressionLevel Optimal

    Write-Host "Packaged $($Target.Name) -> $ZipPath" -ForegroundColor Green
}

Write-Host ""
Write-Host "Done. Re-run this script after any change under browser-extension/chromium or browser-extension/firefox." -ForegroundColor Cyan
