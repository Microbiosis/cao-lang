# Dynamic single-package metadata in caolib

The Zig-built offline manager no longer limits a package index, manifest,
dependency/effect declarations or set-pack result to 64 KiB or 128 records.
A regular-file snapshot reads the opened file's actual size and checks EOF.
Package entries and effect rules retain ordered vectors and exact per-kind
name indices (hash collisions use full string equality). Verification and
installation use the original complete manifest and its SHA. Set operations
can produce large manifests; the explicit-dependency-plan requirement and
conflicting-export checks remain unchanged. Vendor and registry-dedup compare
the full copied manifest to the approved snapshot.

CDS1 already consumes dependency rows as a stream, so the manager no longer
imposes an additional metadata buffer limit. It still checks forbidden bytes,
receipt length and end marker. Native CAC1 version constraints are processed
in bounded batches, without imposing the batch count on the whole package.
No native helper protocol or disk-format change is required. The solver's
12,000-work guard, workspace/use row constraints, native ABI and independent
Win64 native resolver limits are outside this change. Metadata snapshots can
still hit actual system memory, allocation and filesystem limits.

## Reproduction

Build manager sources twice using Zig 0.17.1:
```
zig build-exe stdlib/manager/main.zig -O ReleaseSmall -target x86_64-linux-musl
```
Use equivalent aarch64-linux-musl, riscv64-linux-musl and
x86_64-windows-gnu targets. Compile the seven unchanged workspace .cao helpers
for each Linux target (lock-write, lock-compare, effects-check, version-match,
graph-peel, compose, deps-scan) into the profile's native-workspace/linux-TARGET
directory, using the existing Cao compiler. Then run:
```
python3 verification/caolib-package-metadata/verify.py x64 MANAGER QEMU_DIR receipt.json --entries 4096 --profile PROFILE
python3 verification/caolib-package-metadata/verify.py arm64 MANAGER QEMU_DIR receipt-arm.json --profile PROFILE
python3 verification/caolib-package-metadata/verify.py riscv64 MANAGER QEMU_DIR receipt-rv.json --profile PROFILE
```
The suite independently constructs the exact index, manifest, dependency lock
and expected application output; checks same-name/different-kind entries,
large set-pack, late effects, offline vendor and replay, default and native
profiles, and malformed/duplicate/tampered/no-overwrite errors. Linux arm64
and riscv64 execute in QEMU-user, not physical boards. Windows is cross-built
only. This change is in the Zig manager, not the grass compiler/SDK; no new
native compiler or native helper source changes are claimed.

## Verified results (2026-12-31)

- At the historical 128-record boundary the new and prior manager emit
  identical manifest bytes; 129 records are now accepted, the predecessor
  rejects them. Symlink index input also refuses publication.
- Linux x64, ARM64 and RISC-V64: 1,025 entries, 1,024 real requirements,
  77,247-byte index, 143,947-byte manifest, 163,251-byte dependencies,
  and 148,000-byte lock. x64 also tests 4,097 entries with an index of
  308,671 bytes, a 575,051-byte manifest and 416,179-byte dependencies.
  Actual default and native-profile paths produce identical lock, source
  and executable bytes; the executable prints 2. Each full profile rejects
  17 malformed, stale, duplicate, unauthorized-effect or occupied-output
  cases, without publishing partial output. Large registry dedup and
  set-pack are checked independently on each architecture, including the
  4,097-entry x64 manifest.
- The 100-case independent small-graph oracle and predecessor differential
  retains all 34 positives and 66 refusals, with native profiles for three
  positive cases. Actual 1,024-selected-package ABI regression yields
  4406ffff on x64 and 2a00 on ARM/RV. The earlier 5,269,738-byte source,
  1,100,000-byte license, native composition, 5,397,904-byte linked ELF,
  and format-conversion regression also pass on x64.
- All four Zig manager images rebuilt independently byte-for-byte. No
  compiler/native SDK image was changed; the seven unchanged native
  profile helpers were rebuilt from their Cao sources using the existing
  x64 compiler to each Linux target. Reproduction for the boundary test:
  `python3 verification/caolib-package-metadata/verify-boundary.py NEW_X64 OLD_X64`.
