# Compila OpenCarScan.exe in un file solo. Le cartelle di lavoro stanno in E:\pyi_build se c'e' il disco E:, se no in windows\build.
# Uso:  .\windows\build.ps1
param([string]$Lavoro = $(if (Test-Path 'E:\pyi_build') { 'E:\pyi_build\opencarscan' } else { "$PSScriptRoot\build" }))

$ErrorActionPreference = 'Stop'
$radice = Split-Path $PSScriptRoot
$python = Join-Path $radice '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    python -m venv (Join-Path $radice '.venv')
    & $python -m pip install -r "$PSScriptRoot\requirements.txt"
}
$ErrorActionPreference = 'Continue'
& $python "$radice\tools\stili.py" --controlla
if ($LASTEXITCODE) { exit 1 }
& $python "$radice\tools\comuni.py" --controlla
if ($LASTEXITCODE) { exit 1 }
& $python -m unittest discover -s "$PSScriptRoot\test"
if ($LASTEXITCODE) { exit 1 }
& $python -m PyInstaller --noconfirm --workpath "$Lavoro\build" --distpath "$Lavoro\dist" "$PSScriptRoot\opencarscan.spec"
if ($LASTEXITCODE) { exit 1 }
$exe = Get-Item "$Lavoro\dist\OpenCarScan.exe"
'{0}  {1:N1} MB' -f $exe.FullName, ($exe.Length / 1MB)
