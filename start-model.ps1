$ErrorActionPreference = 'Stop'
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    $env:OLLAMA_MODELS = Join-Path $PSScriptRoot '.runtime\models'
}
$env:OLLAMA_HOST = '127.0.0.1:11434'
$localOllama = Join-Path $PSScriptRoot '.runtime\ollama\ollama.exe'
$existingOllama = Get-Command ollama -ErrorAction SilentlyContinue
if ($existingOllama) { $localOllama = $existingOllama.Source }
if (-not (Test-Path -LiteralPath $localOllama)) { throw 'Run setup-model.ps1 or install Ollama first.' }
& $localOllama serve
