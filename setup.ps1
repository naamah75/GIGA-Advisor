$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$py=(Get-Command python.exe).Source
$base=Join-Path $env:LOCALAPPDATA 'GIGA-Advisor'
$runtime=Join-Path $base 'runtime'
& $py -m venv --without-pip $runtime
if ($LASTEXITCODE) {throw 'Creazione ambiente Python non riuscita'}
$exe=Join-Path $runtime 'Scripts\python.exe'
& $py -m pip --python $exe install --only-binary=:all: -r requirements.txt
if ($LASTEXITCODE) {throw 'Installazione incompleta'}
& $exe -B -c "import tkinter,numpy,PIL"
if ($LASTEXITCODE) {throw 'Serve Python con Tk'}
& $exe -B -m unittest -v test_advisor
if ($LASTEXITCODE) {throw 'Test falliti'}
