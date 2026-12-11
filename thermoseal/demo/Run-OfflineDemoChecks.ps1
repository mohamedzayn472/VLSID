[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $OutputDirectory,
    [string] $CompilerBin = 'C:/msys64/ucrt64/bin'
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$out = [IO.Path]::GetFullPath($OutputDirectory)
$val = 'C:/workspace/issue8-opta-val-20261210-1040/src'
$src = 'C:/workspace/issue8-sensor-candidate-20261210-1025/src'
$diag = 'C:/workspace/h017-diag-acq-20261210-1100/src'
$uart = "$repo/thermoseal/ra6e2_trustzone/non_secure"
$tests = "$PSScriptRoot/tests"
$firmware = "$repo/thermoseal/firmware"
$env:Path = "$CompilerBin;" + $env:Path

if (Test-Path -LiteralPath $out) { throw 'Use a fresh test output directory.' }
New-Item -ItemType Directory -Path $out | Out-Null
$flags = @('-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', "-I$tests", "-I$PSScriptRoot",
           "-I$src", "-I$val", "-I$firmware", "-I$diag", "-I$uart")
$sources = @("$tests/demo_host.c", "$PSScriptRoot/demo_logic.c", "$firmware/alarm_policy.c",
             "$val/sensor_ab_store.c", "$val/sensor_lifecycle.c", "$val/window_f32_compact.c",
             "$src/capture.c", "$src/gateway.c", "$src/hmac_sha256.c", "$diag/h017_diag.c",
             "$uart/uart_frame.c")
& (Join-Path $CompilerBin 'gcc.exe') @flags @sources -o "$out/demo_host.exe" -lm
if ($LASTEXITCODE) { throw 'Host compilation failed.' }

& (Join-Path $CompilerBin 'gcc.exe') @flags "$tests/demo_startup_host.c" -o "$out/demo_startup_host.exe"
if ($LASTEXITCODE) { throw 'Host startup-policy compilation failed.' }
& "$out/demo_startup_host.exe"
if ($LASTEXITCODE) { throw 'Host startup-policy checks failed.' }

$key = "$out/offline-test.key"
python -c "from pathlib import Path; import os, sys; Path(sys.argv[1]).write_bytes(os.urandom(32))" $key
if ($LASTEXITCODE) { throw 'Could not create the disposable test key.' }

& "$out/demo_host.exe" $key "$out/uart.bin"
if ($LASTEXITCODE) { throw 'Integration test failed.' }
python -B "$tests/check_uart.py" $out
if ($LASTEXITCODE) { throw 'PC verification test failed.' }
