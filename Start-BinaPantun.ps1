$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) {
    Write-Host 'First start: creating a local Python environment...'
    if (Get-Command python.exe -ErrorAction SilentlyContinue) {
        & python.exe -m venv .venv
    }
    if (-not (Test-Path -LiteralPath $pythonExe) -and (Get-Command py.exe -ErrorAction SilentlyContinue)) {
        & py.exe -3 -m venv .venv
    }
    if (-not (Test-Path -LiteralPath $pythonExe)) {
        throw 'Install Python 3.10 or newer from python.org, enable PATH and try again.'
    }
}
$backendChoice = $env:MODEL_BACKEND
$configPath = Join-Path $PSScriptRoot '.env'
if (Test-Path -LiteralPath $configPath) {
    foreach ($line in Get-Content -LiteralPath $configPath) {
        if (-not $backendChoice -and $line -match '^\s*MODEL_BACKEND\s*=\s*(.+)') { $backendChoice = $Matches[1].Trim().Trim('"').Trim("'") }
    }
}
if ($backendChoice -ne 'transformers') {
    $ready = $false
    try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $ready = $true } catch {}
    if (-not $ready) {
        $runtimeDir = Join-Path $PSScriptRoot '.runtime'
        $localOllama = Join-Path $runtimeDir 'ollama\ollama.exe'
        $existingOllama = Get-Command ollama -ErrorAction SilentlyContinue
        if ($existingOllama -and -not (Test-Path -LiteralPath $localOllama)) {
            $localOllama = $existingOllama.Source
        } elseif (Test-Path -LiteralPath $localOllama) {
            $env:OLLAMA_MODELS = Join-Path $runtimeDir 'models'
        }
        if (Test-Path -LiteralPath $localOllama) {
            $env:OLLAMA_HOST = '127.0.0.1:11434'
            Start-Process -FilePath $localOllama -ArgumentList 'serve' -WindowStyle Hidden -WorkingDirectory $PSScriptRoot | Out-Null
            for ($attempt = 0; $attempt -lt 20; $attempt++) {
                Start-Sleep -Milliseconds 500
                try {
                    $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2
                    break
                } catch {}
            }
        }
    }
}
& $pythonExe -X utf8 (Join-Path $PSScriptRoot 'backend.py')
exit $LASTEXITCODE
