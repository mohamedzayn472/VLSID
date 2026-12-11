# Authentication source handoff

The parent commit 56c8f9865e9d33c0bfa2bef07a7b8dfb281b5d31 carries the recovered host integration. The adjacent prototype directory contains the original 65 companion files, including 11 C test programs and the Python end-to-end test. Its reference verifier is the snapshot used by the prototype. Shathish owns confirmation of the mapping to the project verifier.

## Reproduce on a host

From the repository root, run:

    python -B -m unittest discover -s verification/tests -v
    python -B thermoseal/host/preflight.py --output ../auth-preflight-new

Choose a fresh output directory. From auth_handoff/prototype on Windows, run:

    ./check-host.ps1 -Python python.exe

On Linux, from the same prototype directory, run:

    bash ../../thermoseal/docs/auth_handoff/check-prototype.sh

The scripts specify the compiler flags and fixture checks. Original Linux logs use Python 3.12.16 and GCC 14.2.0. The windows-prefixed logs record the independent recovery rerun with Python 3.12.14 and GCC 16.2.0. The host verification suite passed 15 tests. The prototype passed 11 C programs and the C-to-Python challenge handoff. The fixture validator deliberately rejects missing, altered and unreadable fixtures.

The 41 interruption points in tests/test_freshness_flash.c exercise a simulated storage backend. Target allocation requires Mohamed's approval. Physical enrollment and replay testing after complete power removal remain open. Recovery-token authorization belongs to Role F.
