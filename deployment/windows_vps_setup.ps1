# Windows VPS Deployment Script for SMC BRAIN AI Backend (PowerShell)
# Run as Administrator inside the repository root on Windows Server 2019/2022 or Windows 10/11.

$ErrorActionPreference = "Stop"

Write-Host "1. Checking Python 3.11+ installation..."
python --version

Write-Host "2. Creating isolated virtual environment..."
if (-not (Test-Path ".\.venv")) {
    python -m venv .venv
}

.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt

Write-Host "3. Verifying .env file exists (never commit .env to Git)..."
if (-not (Test-Path ".\.env")) {
    Copy-Item .env.example .env
    Write-Warning "Created .env from .env.example. Fill in SMC_ADMIN_PASSCODE, MT5_BRIDGE_SECRET, and WhatsApp keys before starting."
}

Write-Host "4. Running automated test suite before launch..."
python -m unittest discover -s tests -v

Write-Host "5. Launching FastAPI backend on 127.0.0.1:8000 (front with Caddy/Nginx TLS for external access)..."
uvicorn backend.fastapi_app:app --host 127.0.0.1 --port 8000
