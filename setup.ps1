#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   Z-Isxod Bot - automatic setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# -- Check Python --
$python = $null
foreach ($cmd in @("python3", "python")) {
    $ver = & $cmd --version 2>$null
    if ($LASTEXITCODE -eq 0) { $python = $cmd; break }
}
if (-not $python) {
    Write-Host "[ERROR] Python not found. Install Python 3.11+ from python.org" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}
$verParts = (& $python --version 2>&1) -replace ".*?(\d+\.\d+).*", '$1'
$major, $minor = $verParts -split '\.' | ForEach-Object { [int]$_ }
if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 11)) {
    Write-Host "[ERROR] Need Python >= 3.11. Found: $(& $python --version)" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}
Write-Host "[OK] Python: $(& $python --version)" -ForegroundColor Green

# -- Virtual environment --
$venvPython = Join-Path $ScriptDir ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    Write-Host "[OK] Virtual environment already exists" -ForegroundColor Green
} else {
    Write-Host "[..] Creating virtual environment..." -ForegroundColor Yellow
    & $python -m venv ".venv"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to create .venv" -ForegroundColor Red
        Read-Host "Press Enter to exit"
        exit 1
    }
    Write-Host "[OK] Virtual environment created" -ForegroundColor Green
}

# -- Install dependencies --
$pip = & $venvPython -m pip --version 2>$null
if ($LASTEXITCODE -eq 0 -and $pip) {
    Write-Host "[OK] pip already available" -ForegroundColor Green
} else {
    Write-Host "[..] Installing pip..." -ForegroundColor Yellow
    & $python -m ensurepip --upgrade 2>$null
}
Write-Host "[..] Installing dependencies..." -ForegroundColor Yellow
& $venvPython -m pip install --upgrade pip -q
& $venvPython -m pip install -r requirements.txt -q
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Failed to install dependencies" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}
Write-Host "[OK] Dependencies installed" -ForegroundColor Green

# -- Verify C extensions --
Write-Host "[..] Verifying C extensions..." -ForegroundColor Yellow
$extError = $null
try {
    & $venvPython -c "import greenlet._greenlet; import pydantic_core._pydantic_core"
    if ($LASTEXITCODE -ne 0) { throw "exit code $LASTEXITCODE" }
} catch {
    $extError = $_.Exception.Message
}
if ($extError) {
    Write-Host "[ERROR] Python $(& $venvPython --version) is incompatible." -ForegroundColor Red
    Write-Host "        Required C extensions are missing (greenlet/pydantic-core)." -ForegroundColor Red
    Write-Host "        Install Python 3.11 or 3.12 from python.org and run setup again." -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}
Write-Host "[OK] C extensions verified" -ForegroundColor Green

# -- Check .env --
$envFile = Join-Path $ScriptDir ".env"
if (Test-Path $envFile) {
    Write-Host "[OK] .env found" -ForegroundColor Green
    $envContent = Get-Content $envFile -Raw
    $needsToken = $envContent -notmatch 'BOT_TOKEN=.+' -or $envContent -match 'BOT_TOKEN=your_bot_token_here'
} else {
    Write-Host "[..] .env not found, creating..." -ForegroundColor Yellow
    $needsToken = $true
}

if ($needsToken) {
    $botToken = Read-Host "Enter bot token (from @BotFather)"
    if ([string]::IsNullOrWhiteSpace($botToken)) {
        Write-Host "Token is required. Run setup.ps1 again." -ForegroundColor Red
        Read-Host "Press Enter to exit"
        exit 1
    }
    @"
# Bot configuration
BOT_TOKEN=$botToken

# Your Telegram ID (for /stat access)
OWNER_ID=0

# Encryption key for API keys (leave empty to auto-generate)
ENCRYPTION_SECRET_KEY=

# Mention names in group chats
GROUP_TARGET_NAMES=jack,ken
"@ | Out-File -FilePath $envFile -Encoding UTF8
    Write-Host "[OK] .env created" -ForegroundColor Green
}

# -- Workspaces directory --
$workspacesDir = Join-Path $ScriptDir "workspaces"
if (-not (Test-Path $workspacesDir)) {
    New-Item -ItemType Directory -Path $workspacesDir | Out-Null
    Write-Host "[OK] workspaces/ folder created" -ForegroundColor Green
} else {
    Write-Host "[OK] workspaces/ folder already exists" -ForegroundColor Green
}

# -- Tests --
Write-Host ""
Write-Host "--- Running tests ---" -ForegroundColor Cyan
& $venvPython -m pytest tests/ -v
if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARN] Some tests failed. Check output above." -ForegroundColor Yellow
} else {
    Write-Host "[OK] All tests passed!" -ForegroundColor Green
}

# -- Launch --
Write-Host ""
Write-Host "----------------------------------------" -ForegroundColor Cyan
Write-Host "Setup complete!" -ForegroundColor Cyan
Write-Host ""
$launch = Read-Host "Launch bot now? (Y/n)"
if ($launch -eq "n" -or $launch -eq "N") {
    Write-Host "To run manually: .venv\Scripts\python.exe bot.py"
} else {
    & $venvPython bot.py
}
Read-Host "Press Enter to exit"
