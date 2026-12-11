[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $OutputDirectory,
    [string] $EnrollmentHeader,
    [switch] $ProvisionOnly
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path.Replace('\','/')
$demo = $PSScriptRoot.Replace('\','/')
$base = 'C:/workspace/h017-timing-rebuild-20261210-183223'
$stage = 'C:/workspace/h017-diag-acq-20261210-1100'
$val = 'C:/workspace/issue8-opta-val-20261210-1040'
$producer = 'C:/workspace/issue8-sensor-candidate-20261210-1025'
$drivers = 'C:/workspace/issue8-opta-paired-20261210-1050'
$target = 'C:/workspace/f08-10h2-correctness-20261209-1105'
$irq = 'C:/workspace/h017-uart-irq-rebuild-20261210-160508'
$secureFsp = 'C:/workspace/thermoseal-7e-item6-20261208/item6-e2studio-check-20261208-150913/ws/thermoseal_s'
$out = [IO.Path]::GetFullPath($OutputDirectory).Replace('\','/')
$tools = Join-Path $env:LOCALAPPDATA 'Programs\Renesas\RA\e2studio_v2026-07_fsp_v6.6.0\toolchains\gcc_arm\arm-gnu-toolchain-13.2.Rel1-mingw-w64-i686-arm-none-eabi\bin'
$ascii = [Text.Encoding]::ASCII
$nl = [string][char]10

function Arm([string] $Name, [string[]] $Arguments) {
    & (Join-Path $tools "arm-none-eabi-$Name.exe") @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Name failed with exit code $LASTEXITCODE" }
}
function Confirm-Hash([string] $Path, [string] $Expected) {
    if ((Get-FileHash -LiteralPath $Path).Hash -cne $Expected) { throw "Baseline hash mismatch for $Path." }
}
function Replace-Once([string] $InputText, [string] $Before, [string] $After) {
    if ([regex]::Matches($InputText, [regex]::Escape($Before)).Count -ne 1) { throw "Expected one match for $Before." }
    $InputText.Replace($Before, $After)
}
function Compile([string] $Name, [string] $Flags, [string] $Source) {
    $rsp = "$out/$Name.rsp"
    [IO.File]::WriteAllText($rsp, "$Flags -c -o ""$out/$Name.o"" ""$Source""", $ascii)
    Arm 'gcc' @("@$rsp")
}

if ($ProvisionOnly -and $EnrollmentHeader) { throw 'Enrollment applies to the normal demo pair.' }
$sName = if ($ProvisionOnly) { 'thermoseal_demo_provision' } else { 'thermoseal_demo_s' }
if ((Test-Path -LiteralPath "$out/$sName.elf") -or (Test-Path -LiteralPath "$out/link-s.rsp")) {
    throw 'Use a fresh build directory.'
}
New-Item -ItemType Directory -Path $out -Force | Out-Null
Confirm-Hash "$base/thermoseal_s_h017_code_only.bin" 'F5C7B8DEFDB8F868633EB86DC4EE3C84409A673C077DE065D649AAAF549C29BC'
Confirm-Hash "$base/thermoseal_ns_h017.bin" '365748FA0FD9388554A4C9F6A512E4B0EC602712C5C197BBE57C3323DEE1A5AB'
Arm 'gcc' @('--version') | Select-Object -First 1

$includes = "-I""$demo"" -I""$producer/src"" -I""$val/src"" -I""$repo/thermoseal/firmware"" -I""$stage/src"" "
$sFlags = (Get-Content -LiteralPath "$base/compile-h017_secure_acq.rsp" -Raw) -replace '(?s)\s-c\s+-o\s+.+$', ''
if ($ProvisionOnly) {
    Compile 'provision' ($includes + $sFlags) "$demo/provision.c"
    Compile 'provision_target' ($includes + $sFlags) "$demo/provision_target.c"
} else {
    $acq = (Get-Content -LiteralPath "$base/h017_secure_acq.c" -Raw) -replace '\r\n', $nl
    $acq = [regex]::Replace($acq, '(?m)^int32_t thermoseal_h017_[^\n;]+;\n', '')
    $attr = '__attribute__((cmse_nonsecure_entry))' + $nl
    $acq = Replace-Once $acq ($attr + 'int32_t thermoseal_h017_configure_nsc(const h017_run_cfg_t *ns_cfg)') 'static int32_t demo_h017_configure(const h017_run_cfg_t *cfg)'
    $acq = [regex]::Replace($acq, '(?s)    if \(!ns_cfg \|\|.*?memcpy\(&local_cfg, ns_cfg, sizeof\(local_cfg\)\);\n', '')
    $acq = Replace-Once $acq 'h017_diag_init(&g_h017, &local_cfg,' 'h017_diag_init(&g_h017, cfg,'
    $acq = Replace-Once $acq ($attr + 'int32_t thermoseal_h017_arm_nsc(void)') 'static int32_t demo_h017_arm(void)'
    $end = $acq.IndexOf($attr + 'int32_t thermoseal_h017_disarm_nsc')
    if ($end -lt 0) { throw 'Expected end of shared H-017 acquisition code.' }
    [IO.File]::WriteAllText("$out/demo_adc.c", ($acq.Substring(0, $end) + '#include "demo_adc.inc"' + $nl), $ascii)

    $uart = Get-Content -LiteralPath "$stage/src/h017_ns_uart_export.c" -Raw
    $end = $uart.IndexOf('static int uart_write_cstr_ns')
    if ($end -lt 0) { throw 'Expected end of the shared H-017 UART code.' }
    $uart = [regex]::Replace($uart.Substring(0, $end), '(?m)^extern int32_t thermoseal_h017_[^\r\n]+\r?\n', '')
    [IO.File]::WriteAllText("$out/demo_ns.c", ($uart + '#include "demo_ns.inc"' + $nl), $ascii)

    $nsFlags = (Get-Content -LiteralPath "$irq/compile-irq.rsp" -Raw) -replace '(?s)\s-c\s+-o\s+.+$', ''
    $uartSource = "$repo/thermoseal/ra6e2_trustzone/non_secure"
    $uartFlags = "-I""$uartSource"" -I""$drivers/cfg"" -I""$drivers/fsp_drivers/ra/fsp/inc/api"" -I""$drivers/fsp_drivers/ra/fsp/inc/instances"" "
    $enrollmentFlags = ''
    if ($EnrollmentHeader) {
        Copy-Item -LiteralPath $EnrollmentHeader -Destination "$out/demo_enrollment.h"
        $enrollmentFlags = "-DTHERMOSEAL_DEMO_HAS_ENROLLMENT=1 -I""$out"" "
    }
    Compile 'demo_secure' ($enrollmentFlags + $includes + $sFlags) "$demo/demo_secure.c"
    Compile 'demo_logic_s' ($includes + $sFlags) "$demo/demo_logic.c"
    Compile 'demo_alarm' ($includes + $sFlags) "$repo/thermoseal/firmware/alarm_policy.c"
    Compile 'demo_adc' ($includes + $sFlags) "$out/demo_adc.c"
    Compile 'demo_uart_frame' $nsFlags "$uartSource/uart_frame.c"
    Compile 'demo_ns' ($includes + $uartFlags + $nsFlags) "$out/demo_ns.c"

    # Recompile the exact FSP startup with the execution-plan stack budget.
    $stackCfg = Get-Content -LiteralPath "$drivers/cfg/bsp_2560/bsp_cfg.h" -Raw
    $stackCfg = Replace-Once $stackCfg 'BSP_CFG_STACK_MAIN_BYTES (0xA00)' 'BSP_CFG_STACK_MAIN_BYTES (0x1000)'
    [IO.File]::WriteAllText("$out/bsp_cfg.h", $stackCfg, $ascii)
    Compile 'demo_startup' ("-I""$out"" " + $sFlags) "$secureFsp/ra/fsp/src/bsp/cmsis/Device/RENESAS/Source/startup.c"

    $pins = Get-Content -LiteralPath "$stage/cfg/target/pin_data_h017.c" -Raw
    $pins = Replace-Once $pins 'GPIO Output Low, Secure' 'GPIO Output High, Secure'
    $pins = Replace-Once $pins 'IOPORT_CFG_PORT_OUTPUT_LOW' 'IOPORT_CFG_PORT_OUTPUT_HIGH'
    [IO.File]::WriteAllText("$out/demo_pin_data.c", $pins, $ascii)
    Compile 'demo_pin_data' $sFlags "$out/demo_pin_data.c"

    # Use the hardened recovery snapshot already linked by the demo.
    $fault = Get-Content -LiteralPath "$target/src/secure_fault_monitor.c" -Raw
    $fault = $fault -replace '\r\n', $nl
    $fault = Replace-Once $fault '#include "thermoseal_diag_policy.h"' ('#include "thermoseal_diag_policy.h"' + $nl + '#include "demo_fault_policy.h"')
    $fault = Replace-Once $fault '(0U != (fault->sfsr & (1U << 3)))' 'demo_secure_fault_status(fault->sfsr)'
    $fault = Replace-Once $fault '(0U != (g_fault_record.sfsr & (1U << 3)))' '(demo_secure_fault_status(g_fault_record.sfsr))'
    $fault = Replace-Once $fault ('    g_fault_record.magic = 0U;' + $nl + $nl + '    /* Capture hardware exception information. */') (
        '    (void)R_IOPORT_PinWrite(&g_ioport_ctrl, BSP_IO_PORT_01_PIN_04, BSP_IO_LEVEL_HIGH);' + $nl +
        '    g_fault_record.magic = 0U;' + $nl + $nl + '    /* Capture hardware exception information. */')
    $bind = '    g_retained_capture_stage =' + $nl +
        '        (1U == thermoseal_recovery_metadata_bind_record(event_id, body.crc32)) ? 2U : 11U;'
    $bindChecked = @'
    if (1U != thermoseal_recovery_metadata_bind_record(event_id, body.crc32))
    {
        g_retained_fault_record.commit = 0U;
        __DSB();
        g_retained_capture_stage = 11U;
        return;
    }
    g_retained_capture_stage = 2U;
'@
    $fault = Replace-Once $fault $bind $bindChecked
    [IO.File]::WriteAllText("$out/demo_fault_monitor.c", $fault, $ascii)
    Compile 'demo_fault_monitor' ($includes + $sFlags) "$out/demo_fault_monitor.c"

    $warm = (Get-Content -LiteralPath "$target/src/hal_warmstart.c" -Raw) -replace '\r\n', $nl
    $startup = 'void R_BSP_WarmStart (bsp_warm_start_event_t event)'
    $warm = Replace-Once $warm $startup ('#include "demo_reset_prepare.inc"' + $nl + $nl + $startup)
    $pinsReady = '        /* Configure pins. */'
    $warm = Replace-Once $warm $pinsReady ('        demo_prepare_next_reset();' + $nl + $nl + $pinsReady)
    [IO.File]::WriteAllText("$out/demo_warmstart.c", $warm, $ascii)
    Compile 'demo_warmstart' ($includes + $sFlags) "$out/demo_warmstart.c"
    }

    # Reuse the qualified BSP and peripherals. The demo entry owns signing
    # startup and excludes recovery/logger Flash writers and their debugger roots.
    $sLink = ((Get-Content -LiteralPath "$base/link-s.rsp") | Where-Object { $_ -notmatch '^"-Wl,--undefined=' }) -join $nl
    $sEntry = if ($ProvisionOnly) {
        """$out/provision_target.o"" ""$out/provision.o"""
    } else {
        """$out/demo_secure.o"" ""$out/demo_logic_s.o"" ""$out/demo_alarm.o"""
    }
    $sAdc = if ($ProvisionOnly) { '' } else { """$out/demo_adc.o""" }
    $sLink = Replace-Once $sLink """$target/build/deploy-1536-run1/hal_entry.o""" $sEntry
    $sLink = Replace-Once $sLink """$drivers/build/sensor_opta_hw_glue.o""" ''
    $sLink = Replace-Once $sLink """$base/h017_secure_acq.o""" $sAdc
    if (!$ProvisionOnly) {
        $sLink = Replace-Once $sLink """$drivers/build/msp-2560/startup.o""" """$out/demo_startup.o"""
        $sLink = Replace-Once $sLink """$stage/build/s/pin_data_h017.o""" """$out/demo_pin_data.o"""
        $sLink = Replace-Once $sLink """$target/build/deploy-1536-run1/secure_fault_monitor.o""" """$out/demo_fault_monitor.o"""
        $sLink = Replace-Once $sLink """$target/build/deploy-1536-run1/hal_warmstart.o""" """$out/demo_warmstart.o"""
    }
    foreach ($name in 'fault_log_append.o','fault_log_flash_ra.o','secure_journal_flash_ra.o','secure_journal_storage.o','secure_recovery_auth_provider.o','secure_recovery_consume.o') {
        $matches = @($sLink.Split([char]10) | Where-Object { $_.EndsWith('/' + $name + '"') })
        if ($matches.Count -ne 1) { throw "Unexpected link input count for $name." }
        $sLink = Replace-Once $sLink $matches[0] ''
    }
    foreach ($extension in 'elf','map') {
        $sLink = Replace-Once $sLink "$base/thermoseal_s_h017.$extension" "$out/$sName.$extension"
    }
    if ($ProvisionOnly) {
        $sLink = Replace-Once $sLink '"-Wl,--cmse-implib"' ''
        $sLink = Replace-Once $sLink """-Wl,--out-implib,$base/cmse_import.o""" ''
    } else {
        $sLink = Replace-Once $sLink "$base/cmse_import.o" "$out/cmse_import.o"
    }
    [IO.File]::WriteAllText("$out/link-s.rsp", $sLink, $ascii)
    Arm 'gcc' @("@$out/link-s.rsp")

    if (!$ProvisionOnly) {
    $nsLink = Get-Content -LiteralPath "$base/link-ns.rsp" -Raw
    $nsLink = Replace-Once $nsLink '"-Wl,--undefined=g_h017_start_trigger"' ''
    $nsLink = Replace-Once $nsLink """$stage/build/ns/hal_entry_ns_h017.o""" """$out/demo_ns.o"" ""$out/demo_uart_frame.o"""
    $nsLink = Replace-Once $nsLink """$stage/build/ns/h017_ns_uart_export.o""" ''
    foreach ($extension in 'elf','map') {
        $nsLink = Replace-Once $nsLink "$base/thermoseal_ns_h017.$extension" "$out/thermoseal_demo_ns.$extension"
    }
    $nsLink = Replace-Once $nsLink "$base/cmse_import.o" "$out/cmse_import.o"
    [IO.File]::WriteAllText("$out/link-ns.rsp", $nsLink, $ascii)
    Arm 'gcc' @("@$out/link-ns.rsp")
    }

    Arm 'objcopy' @('-O','binary','--remove-section=__option_setting*',"$out/$sName.elf","$out/demo-s-unpadded.bin")
    $secure = [IO.File]::ReadAllBytes("$out/demo-s-unpadded.bin")
    if ($secure.Length -eq 0 -or $secure.Length -gt 0x8000 -or (!$ProvisionOnly -and $secure.Length -lt 0x7C00)) {
        throw "Unexpected Secure code length: $($secure.Length)"
    }
    $padded = [byte[]]::new(0x8000)
    [Array]::Copy($secure, $padded, $secure.Length)
    for ($i = $secure.Length; $i -lt $padded.Length; $i++) { $padded[$i] = 0xFF }
    $sBinary = "$out/${sName}_code_only.bin"
    [IO.File]::WriteAllBytes($sBinary, $padded)
    if ($ProvisionOnly) {
        $symbols = @(Arm 'nm' @('-n', "$out/$sName.elf"))
        $symbols | Set-Content "$out/symbols-s.txt" -Encoding ascii
        Arm 'readelf' @('-lW', "$out/$sName.elf") | Set-Content "$out/load-s.txt" -Encoding ascii
        $mailbox = @($symbols | Where-Object { $_ -match '^[0-9a-f]{8} B g_provision_mailbox$' })
        if ($mailbox.Count -ne 1) { throw 'Expected one Secure provisioning mailbox.' }
        if (@($symbols | Where-Object { $_ -match '(__acle_se_|\sR_FLASH_HP_Erase$|\sfault_log_append|\sjournal_replace)' }).Count) {
            throw 'Provisioner unexpectedly includes a veneer, erase or legacy writer.'
        }
        @{
            format = 1
            mailbox = [Convert]::ToUInt32($mailbox[0].Substring(0,8),16)
            image_sha256 = (Get-FileHash -LiteralPath $sBinary).Hash
        } | ConvertTo-Json | Set-Content "$out/provision-manifest.json" -Encoding ascii
        Get-FileHash -LiteralPath $sBinary | Format-List Path,Hash
        exit
    }
    Arm 'objcopy' @('-O','binary',"$out/thermoseal_demo_ns.elf","$out/thermoseal_demo_ns.bin")
    if ((Get-Item -LiteralPath "$out/thermoseal_demo_ns.bin").Length -gt 0x2000) { throw 'Non-Secure binary exceeded the verified 8 KiB block.' }

    foreach ($side in 's','ns') {
        $elf = "$out/thermoseal_demo_$side.elf"
        Arm 'nm' @('-n', $elf) | Set-Content "$out/symbols-$side.txt" -Encoding ascii
        Arm 'readelf' @('-lW', $elf) | Set-Content "$out/load-$side.txt" -Encoding ascii
    }
    Get-FileHash -LiteralPath "$out/thermoseal_demo_s_code_only.bin","$out/thermoseal_demo_ns.bin" | Format-List Path,Hash
