# ARM64 / RISC-V64 object plan capacity

The former independent 1,000-role cap came from private three-digit
snapshot and object-cache names. All ARM/RV object discovery, replay,
role selection, source lookup and object-cache cleanup now use
variable decimal names, retaining the three-digit spelling through
999. No wire format changes: CSP1, CAO-DEPS-LOCK 1, CBL3, CMS1 and CMR1
remain intact. The role-count representation bound follows the actual
provider formats: eight-byte header and at least 68 bytes per member,
within the U32 payload length, plus two separately locked app and
standard-library roles. Actual object lengths, aggregate CMR1 bytes,
source metadata, allocation and linker/image limits are still checked.
This is not an unlimited object count.

The builder reads the exact CSP1 snapshot in bounded chunks and checks
EOF, instead of routing a potentially large structure through a
signed-int-valued whole-file read. It preserves the explicit and
automatic ABI role order, independently pinned source SHA-256,
compiler output bytes, reviewed CBL3 records and final linker checks.
The separate x64 and Win64 object ABI limits are unchanged.

## Reproduction

```sh
verification/csp1-plan-capacity/build-reference.sh ZIG OUT
python verification/armrv-object-plan-capacity/verify.py arm64 QEMU_DIR ZIG BASELINE RECEIPT --count 1001 --plan-only
python verification/armrv-object-plan-capacity/verify.py riscv64 QEMU_DIR ZIG BASELINE RECEIPT --count 1001 --plan-only
python verification/armrv-object-plan-capacity/verify.py arm64 QEMU_DIR ZIG BASELINE RECEIPT --count 17
python verification/armrv-object-plan-capacity/verify.py riscv64 QEMU_DIR ZIG BASELINE RECEIPT --count 33 --explicit
```

The test assembles three real architecture-specific template objects
and renames only their equal-width, null-terminated ELF symbol names,
preserving section, symbol and relocation layout. Each fragment is
encoded in actual Cao source. The generated registry deliberately
interleaves package and fragment names; independent expected locks,
plans, CMS1 and CMR1 rows pin every byte. The provider chain invokes
each distinct helper. The large-case compiler route may be selected
explicitly with `--cross-compiler /abs/linux-x64/cao`: only the
compiler invocations use the actual x64 Cao cross compiler; all
other target tools, emitter executables, classifier, linker and
application run in matching QEMU. Sample source snapshots 0, 1 and
the last are also compiled with the matching native target compiler
and required to emit exactly the same machine code. This explicitly
distinguishes cross-compiled large builds from matching-native
compiler execution of the smaller cases.

The 999/1,000/1,001 role tests compare prior and new executables.
Previous and new solvers accept and produce exact plan/lock at 999
and 1,000, while the previous resolver refuses 1,001 and the upgraded
resolver verifies all 1,001 independent snapshots, including 1000.cao.
These are plan tests, not executable evidence.

## Verified build coverage

The wide actual builds use 1,002 selected roles across 16 packages, with
1,000 provider-side ELF members in the canonical CMR1 payload. The last
snapshot uses `1001.cao`; ARM64 automatic classification also traverses
the cache indices above 999. ARM64 chooses the ABI roles automatically;
RV64 has all three explicit owners. Each helper has a distinct symbol
and participates in the chain. The generated app computes 1,021 for
inputs 9 and 10, and refuses the arithmetic overflow test. Both wide
routes compile through the explicitly selected real x64 Cao cross
compiler; the three matching-native compiler sample outputs for each
architecture match exactly. The earlier matching-native-only run at
this scale was stopped due to compiler runtime, not reported as passed.

| Platform | Roles | Lock bytes | CSP1 bytes | CMS1 bytes | CMR1 bytes | Fresh / reviewed |
|---|---:|---:|---:|---:|---:|---:|
| ARM64 QEMU, cross compiler | 1,002 | 107,886 | 65,135 | 68,008 | 771,864 | 587.299 / 569.694 s |
| RV64 QEMU, cross compiler | 1,002 | 107,886 | 65,135 | 68,008 | 923,848 | 651.610 / 634.255 s |

The reviewed result matches the fresh lock, plan, and executable
byte-for-byte, without changing the approved inputs. Omitted, reordered
and wrong-digest final locked roles refuse and remove their private
staging directories. These timings include shared host load and the
explicit cross-runner overhead; no speedup claim is made.

Separate full matching-native compiler runs verified ARM64 17 automatic
roles (output 36) and RV64 33 explicit roles (output 52), each with
fresh/reviewed exact records, actual run and three lock refusals.
Both ordinary source SDKs verified 1,026 ordered snapshots (66,695-byte
plan, 93,318-byte lock), exact/range/reviewed builds, app output 1 and
10 refusal/cleanup cases. All six changed target tools were
reconstructed by both matching native Cao source-decoder generations
and match the development reference. The unchanged x64 references
match the retained sources; the x64 compiler was rebuilt twice from
its own source. The unchanged ARM/RV compiler was cross-emitted exactly
and smoke-run in QEMU; this is not a new full target-native compiler
self-build. Four Zig managers were independently cross-built and
matched the retained distribution. No physical ARM/RV or Windows OS
runtime claim. The JSON receipts next to this document preserve exact
measurements and hashes.
