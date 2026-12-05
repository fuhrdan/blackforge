$ErrorActionPreference = "Stop"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Python 3.11+ required" }
python -c "import sys; assert sys.version_info >= (3,11)"
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install --upgrade pip wheel
pip install -e ".[dev]"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Warning "Docker Desktop absent: falling back to Job Object sandbox (experimental)"
}
blackforge init
Write-Host "installed. run: blackforge serve"