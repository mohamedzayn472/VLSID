# ThermoSeal authentication engine handoff

This archive contains the host-verified authentication prototype from the third revision of `vlsid_project.zip` (SHA-256 `99826ba26659ca5eea634a1f8b9f51077d24d1cf728cf49a9e76890f5166a3f7`). It includes the C engine, mock backends, native tests, integration notes, and the public synthetic TSW1 fixture. The bundled reference verifier supports the end-to-end host test.

## Run the host tests on Windows

Extract the archive into its own folder. Open PowerShell in the extracted folder with native GCC and Python 3 on PATH.

```powershell
.\check-host.ps1
```

Use `-Python <path-to-python.exe>` if Python is installed outside PATH. The script builds and runs eleven C suites and the Python challenge handoff test. It writes compiler outputs to `build/`.

## Integration status

Host tests cover challenge handoff, fixture validation, freshness, and simulated Flash recovery. The engine is a standalone prototype awaiting a focused GitHub handoff and target integration. The Renesas ARM build, physical Flash recovery, and sensor measurements are pending.

Store the ZIP with the team backups. Keep this source snapshot separate from the active e² studio projects.
