$ErrorActionPreference = 'Stop'
$runtimePath = Join-Path $PSScriptRoot '.runtime'
$ollamaFolder = Join-Path $runtimePath 'ollama'
$ollamaExe = Join-Path $ollamaFolder 'ollama.exe'
New-Item -ItemType Directory -Path $ollamaFolder -Force | Out-Null
$existingOllama = Get-Command ollama -ErrorAction SilentlyContinue
if ($existingOllama) { $ollamaExe = $existingOllama.Source }
if (-not (Test-Path -LiteralPath $ollamaExe)) {
    $archivePath = Join-Path $runtimePath 'ollama-windows-amd64.zip'
    Write-Host 'Downloading portable Ollama from its official GitHub release...'
    & curl.exe --fail --location --retry 3 --output $archivePath 'https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip'
    if ($LASTEXITCODE -ne 0) { throw 'Ollama download failed.' }
    Expand-Archive -LiteralPath $archivePath -DestinationPath $ollamaFolder -Force
}
if (-not $existingOllama) { $env:OLLAMA_MODELS = Join-Path $runtimePath 'models' }
$env:OLLAMA_HOST = '127.0.0.1:11434'
$responding = $false
try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3; $responding = $true } catch {}
if (-not $responding) {
    Start-Process -FilePath $ollamaExe -ArgumentList 'serve' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimePath 'ollama-stdout.log') -RedirectStandardError (Join-Path $runtimePath 'ollama-stderr.log') | Out-Null
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Milliseconds 500
        try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $responding = $true; break } catch {}
    }
}
if (-not $responding) { throw 'Ollama did not start. See .runtime logs.' }
& $ollamaExe pull 'gemma3:4b'
if ($LASTEXITCODE -ne 0) { throw 'Gemma model download failed.' }
Write-Host 'Gemma is ready. Double-click Start-BinaPantun.cmd to run the application.'
