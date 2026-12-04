# Flash proposal awaiting Mohamed's approval

Assumption for the host fit test only: the entire [0x08000000, 0x08001000) range can be Secure Data Flash. The December 4 secure_fault_log.h gives log extent and record geometry only. Earlier notes mention a 1 KiB Secure partition. If that boundary is active this map fails containment. Confirm FSP/linker settings, IDAU/SSD configuration and every board writer before allocation.

| Owner | Purpose | Start | Exclusive end | Bytes | 64 B blocks | Required payload | Erase/write lifecycle |
|---|---|---|---|---:|---:|---|---|
| F provisioning | Credentials, ID, version, enrollment binding | 0x08000000 | 0x08000080 | 128 | 2 | Budget 128, serialized format pending | Authorized provision/rotation only |
| F fault logger | Existing v1 fault ring | 0x08000080 | 0x08000D40 | 3264 | 51 | 51 × 64 | Write one slot with CRC and commit last, recycle oldest |
| F Secure capture | Sensor boot journal A | 0x08000D40 | 0x08000D80 | 64 | 1 | 16 proposed | Reserve boot durably before capture, alternate with B |
| F Secure capture | Sensor boot journal B | 0x08000D80 | 0x08000DC0 | 64 | 1 | 16 proposed | Erase inactive peer only |
| F integration | Dedicated scratch | 0x08000DC0 | 0x08000E00 | 64 | 1 | 4-byte test marker | Disposable controlled tests only |
| F controller | Freshness A | 0x08000E00 | 0x08000F00 | 256 | 4 | 148 | Erase inactive, program 144 bytes, verify, commit final 4 bytes |
| F controller | Freshness B | 0x08000F00 | 0x08001000 | 256 | 4 | 148 | Alternate with A |

The 16-byte design holds magic, sensor boot counter, commit sequence and CRC. It cannot recover verifier sequence, challenge, frame hash, boot history or controller epoch. The controller record includes these plus device/origin, generation, state flags, format, CRC and commit marker. One slot pair is budgeted for a single controller/device stream. Approve a different capacity model before multi-device use.

**Writers in scope.** The supplied board header exposes thermoseal_log_write_test with a debugger arm and a synthetic marker, selftest and scan. The record has CRC at 56 and commit at 60. The implementation of the live board logger and the FSP project are absent. Inventory the fatal-fault append, test/selftest, cleanup, production provisioning and boot paths against F's build. The isolation plan uses 0x08000000 as a dummy marker; that aliases provisioning. A destructive marker exercise there must be retired on provisioned boards. F must approve adapting the diagnostic to dedicated scratch or a disposable image. The prototype Flash adapter writes during epoch increment and freshness save. Key set/revoke and reserve_boot are platform writers. The host mock, test fixture writers and PC SQLite have no target address.

**Migration.** Capacity drops from 62 to 51 records (11 displaced). Before any cutover, quiesce all writers, export and verify all 62 slots including sequence, CRC and commit, archive displaced records, and agree which 51 to retain. Update scan, wrap, erase and write-test bounds together, verify retained data and prevent old firmware from using the old tail. Only then initialize the new regions under a separate board procedure. No board allocation is authorized by this host check.
