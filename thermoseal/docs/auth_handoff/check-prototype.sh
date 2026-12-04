#!/usr/bin/env bash
# Run from the extracted ThermoSeal-Authentication-Host-Handoff directory.
set -eu
mkdir -p build
echo 'ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea  reference/VLSID/thermoseal/evidence/synthetic/preflight-20261130/normal.bin' | sha256sum -c -
flags=(-std=c11 -O2 -Wall -Wextra -Werror -Wpedantic -Ithermoseal_security/include -Ithermoseal_security/firmware -Ithermoseal_security/platform)
objects=()
for source in thermoseal_security/{src,firmware,platform}/*.c; do
    strict=(-Wshadow -Wconversion)
    [[ $source == */firmware/* ]] && strict=()
    object=build/$(basename "$source" .c).o
    gcc "${flags[@]}" "${strict[@]}" -c "$source" -o "$object"
    objects+=("$object")
done
for source in tests/test_*.c; do
    binary=build/$(basename "$source" .c).exe
    gcc "${flags[@]}" -Wshadow -Wconversion "$source" "${objects[@]}" -lm -o "$binary"
    "$binary"
done
python -B tests/test_challenge_handoff_e2e.py
