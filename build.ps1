# Build dist\SabljaCVBuilder.exe (portable / itch.io) and dist\SabljaCVBuilder-Setup.exe (installer)
#   .\build.ps1
# Needs: pip install -r requirements.txt pyinstaller flet-cli==1.1.2   and Inno Setup 6 (ISCC.exe).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$ver = (Select-String -Path cvbuilder\__init__.py -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "Building Sablja CV Builder $ver"
$py = if (Test-Path .venv\Scripts\python.exe) { ".venv\Scripts\python.exe" } else { "python" }
& $py -m flet_cli.cli pack main.py -y --name SabljaCVBuilder --icon assets\icon.ico --distpath build\app `
    --add-data "assets;assets" --product-name "Sablja CV Builder" --file-description "Sablja CV Builder" `
    --company-name "Sablja" --product-version $ver --file-version "$ver.0" --copyright "Sablja"
if ($LASTEXITCODE -ne 0) { throw "flet pack failed" }
Remove-Item SabljaCVBuilder.spec -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path dist | Out-Null
Copy-Item -Force build\app\SabljaCVBuilder.exe dist\SabljaCVBuilder.exe
Write-Host "Portable EXE ready: dist\SabljaCVBuilder.exe" -ForegroundColor Cyan
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found" }
& $iscc /Qp "/DAppVersion=$ver" installer\setup.iss
if ($LASTEXITCODE -ne 0) { throw "ISCC failed" }
Write-Host "Done: dist\SabljaCVBuilder.exe & dist\SabljaCVBuilder-Setup.exe" -ForegroundColor Green
