# Sahaf.exe dosyasını derler. Çıktı: -Cikti klasörü (varsayılan: bir üst klasör)
param([string]$Python = "$env:USERPROFILE\.pdfindir-venv\Scripts\python.exe", [string]$Cikti = (Split-Path $PSScriptRoot))
$ErrorActionPreference = 'Stop'
$is = Join-Path ([IO.Path]::GetTempPath()) 'pdfindir-derleme'
& $Python "$PSScriptRoot\simge_uret.py"
if ($LASTEXITCODE) { exit 1 }
& $Python -m PyInstaller --noconfirm --onefile --windowed --name Sahaf --log-level WARN `
  --icon "$PSScriptRoot\arayuz\simge.ico" --add-data "$PSScriptRoot\arayuz;arayuz" `
  --collect-all pypdfium2_raw --collect-all pypdfium2 --collect-submodules winrt --collect-binaries winrt `
  --hidden-import pystray._win32 --hidden-import belgeler --hidden-import ses --hidden-import kunye `
  --distpath $Cikti --workpath $is --specpath $is "$PSScriptRoot\main.py"
exit $LASTEXITCODE
