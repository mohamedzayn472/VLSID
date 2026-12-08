param(
    [string]$Compiler = "gcc",
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$compilerPath = (Get-Command $Compiler -CommandType Application).Source
$pythonPath = (Get-Command $Python -CommandType Application).Source

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program exited with code $LASTEXITCODE."
    }
}

Push-Location $PSScriptRoot
try {
    $buildDir = [IO.Directory]::CreateDirectory((Join-Path $PSScriptRoot "build")).FullName
    $env:TEMP = $buildDir
    $env:TMP = $buildDir
    $env:Path = (Split-Path -Parent $compilerPath) + ";" + $env:Path

    $fixture = "reference/VLSID/thermoseal/evidence/synthetic/preflight-20261130/normal.bin"
    $expectedHash = "ECF8958BCC905625A316AFD60E14A9B2ACAFB81F7855F23F1B2DE566AE93DBEA"
    if ((Get-FileHash -LiteralPath $fixture -Algorithm SHA256).Hash -ne $expectedHash) {
        throw "The bundled TSW1 fixture does not match its reference SHA-256."
    }

    $flags = @("-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wpedantic",
               "-Ithermoseal_security/include", "-Ithermoseal_security/firmware",
               "-Ithermoseal_security/platform")
    $strictFlags = @("-Wshadow", "-Wconversion")
    $objects = @()
    foreach ($group in @("src", "firmware", "platform")) {
        $compileFlags = $flags
        if ($group -ne "firmware") { $compileFlags = $flags + $strictFlags }
        foreach ($source in Get-ChildItem -LiteralPath "thermoseal_security/$group" -File -Filter "*.c") {
            $object = Join-Path $buildDir "$($source.BaseName).o"
            Invoke-Checked $compilerPath ($compileFlags + @("-c", $source.FullName, "-o", $object))
            $objects += $object
        }
    }

    foreach ($test in (Get-ChildItem -LiteralPath tests -File -Filter "test_*.c" | Sort-Object Name)) {
        $exe = Join-Path $buildDir "$($test.BaseName).exe"
        Invoke-Checked $compilerPath ($flags + $strictFlags + @($test.FullName) + $objects + @("-lm", "-o", $exe))
        Invoke-Checked $exe @()
    }
    Invoke-Checked $pythonPath @("-B", "tests/test_challenge_handoff_e2e.py")
} finally {
    Pop-Location
}
