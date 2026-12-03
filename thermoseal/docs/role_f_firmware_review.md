# Role F firmware review

**Scope of this review.** The findings below describe the November teammate ZIP. The subsequent local workspace contains flat and paired ELF/map files and archived board observations. The [December 3 review](project_review_2026-12-03.md) records those results and the remaining product integration work.

Reviewed the teammate’s VLSID-main ZIP against the project workspace. The ZIP contains an unpacked FSP 6.6.0 device pack, design notes, a placeholder Non-secure application and a draft Secure gateway wrapper. It contains no generated project pair, Arm ELF files, linker maps, build logs or board captures. Keep the reported BGK LED Blinky check separate from ThermoSeal target verification.

| Checklist item | Verified here | What F needs to show next |
| --- | --- | --- |
| SCI0 UART over J-Link VCOM | The Non-secure C framing helper emits Role V’s two-byte little-endian length prefix and preserves every signed TSW1 byte. Host checks cover 76- and 584-byte boundaries, normal frames and malformed records. | Add the helper to the Non-secure FSP project, then capture and verify an authenticated record over J8. |
| Paired TrustZone projects and Secure stack | Portable core builds on the host. The ZIP lacks both generated FSP projects. The submitted wrapper also expects a Secure gateway instance that the ZIP does not define. | Generate the pair in the pinned FSP 6.6.0 workspace. Provide both Arm ELF files, linker maps, clean build logs, generated clock and partition configuration, and evidence of at least 4 KiB Secure main stack. |
| HOCO and board routing | Renesas specifies 16, 18 and 20 MHz HOCO options. Use the team’s 20 MHz HOCO settings for the board without the fitted 24 MHz main crystal. The pack reports no DAC internal-output routing control on this MCU. | Confirm generated clock settings. Check the physical P014/DA0 to P000/AN000 loopback on the team board and record DAC codes, ADC readings and scope settling. Treat this as a separate bring-up run before attaching the divider. |
| TRNG, provisioning and Data Flash | The RA6E2 FSP header in the ZIP specifies a 64-byte Data Flash erase block and a 4-byte write unit. The ZIP’s notes disagree about flash geometry and boot journal placement. | Freeze a Secure-only allocation that keeps credentials and boot records in separate erase blocks and excludes scratch/log regions. Confirm driver geometry and validate reset recovery with disposable test data. Record the provisioning method without exposing key material. |
| AFE configuration and sampling | The current fit takes one DAC/ADC pair per logical interval and uses `resistor_ohm` as the series divider resistor. Its baseline is the fitted zero-power resistance. The ZIP does not implement `ts_afe_config`, oversampling or differential baselines. | Keep calibration in the Secure adapter. If oversampling is used, collect conversions after settling and publish one calibrated pair per logical interval. Record low-bias and high-bias controls separately until the fit inputs and timing are verified. |

## UART handoff for the Non-secure project

Use [the framing helper](../ra6e2_trustzone/non_secure/uart_frame.c) with an application-owned packet buffer of `TS_UART_PACKET_CAPACITY` bytes. Have the generated Secure gateway copy a sealed record into the buffer after its two-byte prefix. Call `ts_uart_prefix_frame` with the returned body length and submit the result to SCI0 if the returned transfer length is nonzero. Keep the packet buffer stable until the UART transfer completes. Separate debug output from the binary telemetry stream.

The body contains 1–128 samples. Its length is `72 + 4 × count`, or 76–584 bytes. The full UART packet is 78–586 bytes. The prefix is transport metadata. The HMAC and existing wire format are unchanged. Role V already accepts this framing. [Canonical TSW1 protocol](../PROTOCOL_V1.md) · [Role V receiver](../../verification/protocol.py)

Keep the existing Secure gateway checks in [gateway.c](../firmware/gateway.c). The ZIP’s gateway copy dropped the existing result-pointer alignment check. Use the current version for target integration.

## Evidence to return

Record FSP 6.6.0, e² studio 2026-07 and the actual Arm compiler used, as reported by F’s build machine. Attach build evidence and a redacted UART capture to the run register. Keep hardware outcomes pending until there is an identifiable board run.

[Renesas RA6E2 datasheet](https://www.renesas.com/en/document/dst/ra6e2-group-datasheet) · [BGK-RA6E2 kit manual](https://www.renesas.com/en/document/mat/qc-bekitpoc2z-manual)
