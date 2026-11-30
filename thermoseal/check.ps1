param([string]$OutputDirectory)
$ErrorActionPreference = "Stop"
$runtime = Get-Command py -ErrorAction SilentlyContinue
if ($runtime) {
    $pythonPath = $runtime.Source
} else {
    $runtime = Get-Command python -ErrorAction SilentlyContinue
    if ($runtime -and $runtime.Source -notlike '*\Microsoft\WindowsApps\*') {
        $pythonPath = $runtime.Source
    } else {
        $bundledPython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
        if (Test-Path -LiteralPath $bundledPython) { $pythonPath = $bundledPython }
    }
}
if (-not $pythonPath) { throw 'Run host/preflight.py with Python 3.8+ or install the Python launcher.' }
$scriptArgs = @('-B', (Join-Path $PSScriptRoot 'host/preflight.py'))
if ($OutputDirectory) { $scriptArgs += @('--output', $OutputDirectory) }
& $pythonPath @scriptArgs
exit $LASTEXITCODE
