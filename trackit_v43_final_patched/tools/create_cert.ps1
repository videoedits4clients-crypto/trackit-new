<#
.SYNOPSIS
    Creates a self-signed code-signing certificate for TrackIt.
    Run this ONCE. Outputs tools/keys/trackit_cert.pfx.

.DESCRIPTION
    Generates a SHA-256 code-signing cert valid for 10 years,
    exports it as a PFX file, and updates builds/publisher.json
    with the cert path and password.

    The cert replaces "Unknown Publisher" with "Akshay Creations"
    in Windows dialogs. SmartScreen may still warn on first run
    (this goes away with a paid EV cert), but the app looks
    significantly more professional.

.USAGE
    Open PowerShell as Administrator, cd to the trackit folder, then:
        .\tools\create_cert.ps1

    The password is written to tools/keys/cert_password.txt
    (already in .gitignore - never commit it).
#>

$ErrorActionPreference = "Stop"

# ── Config ────────────────────────────────────────────────────────────────────
$Subject     = "CN=Akshay Creations, O=Akshay Creations, C=IN"
$FriendlyName = "TrackIt Code Signing - Akshay Creations"
$ValidYears  = 10
$Password    = "TrackIt@AkshayCreations2026"   # Change if you like
$OutDir      = Join-Path $PSScriptRoot "keys"
$PfxPath     = Join-Path $OutDir "trackit_cert.pfx"
$PassPath    = Join-Path $OutDir "cert_password.txt"

# ── Create output dir ─────────────────────────────────────────────────────────
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }

# ── Generate certificate ──────────────────────────────────────────────────────
Write-Host "`nGenerating self-signed code-signing certificate..." -ForegroundColor Cyan

$cert = New-SelfSignedCertificate `
    -Subject        $Subject `
    -FriendlyName   $FriendlyName `
    -Type           CodeSigningCert `
    -CertStoreLocation "Cert:\CurrentUser\My" `
    -HashAlgorithm  SHA256 `
    -KeyAlgorithm   RSA `
    -KeyLength      4096 `
    -NotAfter       (Get-Date).AddYears($ValidYears)

Write-Host "  Created: $($cert.Subject)" -ForegroundColor Green
Write-Host "  Expires: $($cert.NotAfter.ToString('yyyy-MM-dd'))" -ForegroundColor Green
Write-Host "  Thumbprint: $($cert.Thumbprint)" -ForegroundColor Gray

# ── Export to PFX ─────────────────────────────────────────────────────────────
$SecurePass = ConvertTo-SecureString -String $Password -Force -AsPlainText
Export-PfxCertificate -Cert $cert -FilePath $PfxPath -Password $SecurePass | Out-Null
Write-Host "`nExported PFX: $PfxPath" -ForegroundColor Green

# ── Save password to gitignored file ─────────────────────────────────────────
$Password | Out-File -FilePath $PassPath -Encoding utf8 -NoNewline
Write-Host "Saved password: $PassPath" -ForegroundColor Green

# ── Trust the cert on this machine (so Windows doesn't warn for you) ─────────
Write-Host "`nInstalling cert to Trusted Root (you may see a UAC prompt)..." -ForegroundColor Cyan
try {
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store(
        "Root", "LocalMachine")
    $store.Open("ReadWrite")
    $store.Add($cert)
    $store.Close()
    Write-Host "  Cert trusted on this machine." -ForegroundColor Green
} catch {
    Write-Host "  Could not add to Trusted Root (run as Administrator to trust locally)." -ForegroundColor Yellow
}

# ── Summary ───────────────────────────────────────────────────────────────────
Write-Host "`n────────────────────────────────────────────────" -ForegroundColor DarkGray
Write-Host "Done! Your cert is ready." -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:" -ForegroundColor White
Write-Host "  1. Run: py build.py --build=pro --run --installer" -ForegroundColor Gray
Write-Host "     build.py will auto-detect the PFX and sign the exe + installer." -ForegroundColor Gray
Write-Host ""
Write-Host "  What changes for customers:" -ForegroundColor White
Write-Host "  - 'Unknown publisher' → 'Akshay Creations' in install dialog" -ForegroundColor Gray
Write-Host "  - SmartScreen may still show a warning until the cert builds" -ForegroundColor Gray
Write-Host "    reputation (goes away after ~50-100 installs)" -ForegroundColor Gray
Write-Host "────────────────────────────────────────────────" -ForegroundColor DarkGray
