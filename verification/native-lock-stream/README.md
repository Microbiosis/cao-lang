# CDL2 streaming native lock writer

The experimental native lock serializer now accepts typed rows rather than
CDL1's fixed one-byte package count and 48-package ceiling. The writer
uses only bounded field scratch and row/phase state, not an array of rows.
The manager emits raw typed fields, computes the exact expected output size
using checked arithmetic, reads a regular-file snapshot within that size,
and checks EOF, receipt and canonical row fields. The CLC1 comparator retains
its byte-block protocol but no longer has a fixed 3 × 64 KiB host frame cap.
The on-disk CAO-DEPS-LOCK 1 format is unchanged. An old CDL1 executable
must be replaced with a rebuilt CDL2 writer (see workspace-lock README).
At this release CDG2 graph gate and CDP1 solver capacity were independent and unchanged; CDG2 has since been replaced by CDG3 (see ../native-graph-certificate/README.md).

The stand-alone Cao byte-input instruction returns zero at EOF, so an
extra zero immediately after the A5 terminator is indistinguishable from
EOF to the standalone writer. The manager itself constructs the complete
frame and does not accept external frame bytes; it verifies the exact
output size and all rows before publishing. All nonzero unexpected trailing
bytes and missing terminators reject. There is no serializer fallback.

## Reproduction

Use Zig 0.17.1 to build the caolib managers for the four targets, then use
each target's existing bootstrap Cao under empty PATH to build the
serializer and comparator from source, with matching QEMU-user for ARM64
and RISC-V64. Cross-build Windows separately; a PE build is not Windows
OS acceptance. Place the binaries in a directory as used by verify.py:
managers/caolib-TARGET, cdl2-TARGET, clc1-TARGET, qemu/usr/bin/qemu-ISA,
and legacy/linux-TARGET/lock-write from the preceding release. The legacy
writer is only used for a rejection test.

Run verification/workspace-lock/native/verify.py for standalone frames.
Run verification/native-lock-stream/verify.py WORK TARGET RECEIPT for actual
48, 49, 256 and 1,024-package lock/check/assembly/executable runs and
negative inputs. The separate bound application regression supports
verification/caolib-graph-capacity/verify-bound.py --lock-tools WORK.
The CDG2 full native-profile gate at this release refused more than 48 selected packages. Current CDG3 profiles accept wider graphs.

## Verification results

- Four manager targets: paired independent Zig builds byte-identical. Four
  writer targets: paired pure Cao builds byte-identical; ARM64 and RISC-V64
  built and exercised under matching QEMU-user. Win64 only cross-built.
- Each Linux target accepted a direct 1,024-package, 128-use frame and
  refused 548 malformed inputs. Ordinary and strict lock fixtures match.
- The actual 1,024-package canonical lock is 212,300 bytes and hashes to
  the same bytes on all three Linux targets. The comparator frame is
  425,439 bytes; exact match, same-length mismatch and truncation checked
  using all three native comparator binaries.
- All three actual 48, 49, 256 and 1,024-package cases exercised the
  explicit native writer/check/build/executable path. This is a capacity
  upgrade, not a speedup: x64 authoring the 1,024-package lock took about
  7 seconds versus under a second on the default path; QEMU tests are
  considerably slower and timings were not isolated.
- Actual mixed-library ABI applications with 1,024 selected packages use
  native-authored locks of 207,948 bytes (x64) and 207,967 bytes (ARM/RV).
  x64 uses the writer and comparator through build/replay; ARM/RV use the
  writer to author the lock then the default check/build/replay path.
  Outputs are 4406ffff and 2a00 (little-endian 42) respectively; exact
  executable replay and duplicate/occupied-output refusals passed.
- The full native-profile graph/lock combination was checked at 48 and 49:
  CDG2 still rejects 49. This is not a claim that CDG2 or CDP1 are upgraded.
  The 100-case small graph oracle and ordinary/strict x64 and Win64 cross
  executable regressions are retained. Compiler sources and runtime SDK
  binaries remain untouched.
