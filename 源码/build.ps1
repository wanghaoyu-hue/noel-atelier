param(
    [string]$Python = "python",
    [string]$OutDir = (Join-Path $PSScriptRoot ".."),
    [string]$WorkDir = (Join-Path $env:TEMP "NoelAtelier-build")
)
$ErrorActionPreference = "Stop"
$spec = Join-Path $PSScriptRoot "Noel-Atelier.spec"
& $Python -m PyInstaller --noconfirm --distpath $OutDir --workpath $WorkDir $spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller exited with $LASTEXITCODE" }
Get-Item -LiteralPath (Join-Path $OutDir "Noel-Atelier.exe")
