# NGA Monitor ???? (PowerShell)
# ??: .\deploy.ps1  ?  $env:SERVER="user@host"; .\deploy.ps1

$ErrorActionPreference = "Stop"

# ========== ??????????? ==========
$SERVER = if ($env:SERVER) { $env:SERVER } else { "root@your-server.com" }
$REMOTE_PATH = if ($env:REMOTE_PATH) { $env:REMOTE_PATH } else { "/opt/nga-monitor" }

$FILES = @(
    "main.py",
    "nga_client.py",
    "storage.py",
    "bark_client.py",
    "web.py",
    "Dockerfile",
    "docker-compose.yml",
    "requirements.txt",
    "config.yaml"
)

Write-Host "=========================================="
Write-Host "  NGA Monitor ??"
Write-Host "  ??: $SERVER`:$REMOTE_PATH"
Write-Host "=========================================="

# 1. ??????
Write-Host "[1/3] ??????..."
ssh $SERVER "mkdir -p $REMOTE_PATH"

# 2. ????
Write-Host "[2/3] ????..."
foreach ($f in $FILES) {
    if (Test-Path $f) {
        scp $f "${SERVER}:${REMOTE_PATH}/"
        Write-Host "  ? $f"
    } else {
        Write-Host "  ? ?? $f (?????)"
    }
}

# 3. ???????
Write-Host "[3/3] ???????..."
ssh $SERVER "cd $REMOTE_PATH && docker compose down && docker compose build --no-cache && docker compose up -d"

Write-Host ""
Write-Host "?????????: ssh $SERVER 'cd $REMOTE_PATH && docker compose logs -f'"
