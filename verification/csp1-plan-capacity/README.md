# Ordinary CSP1 source plan capacity

The ordinary Linux source plan formerly enforced 128 fragments in caolib,
explicit plan authoring, exact/range resolution, reviewed lock reconstruction,
and direct replay. Three-digit names and fixed-loop cleanup imposed further
independent limits on the transaction. This change coordinates the ordinary
producers and consumers rather than merely increasing those constants.

* `CSP1\n` and its LF-terminated lowercase SHA-256 rows are unchanged.
  Plan snapshots are ordinary files, read to their actual size, checked for
  exact EOF and complete digest rows, then used without rereading the plan.
* A shared filename function produces minimum three decimal digits:
  `000.cao`–`999.cao`, then `1000.cao` and onwards. This preserves the original
  names, exact ordered use semantics, and repeated use records.
* The native resolver's requested and raw-use vectors grow with checked
  actual counts. Exact, range, and reviewed lock verification retain existing
  package identity, graph, declared effect, manifest digest and use digest
  checks. The Zig exporter now permits large ordinary plans, with an explicit
  overflow guard derived from the native row counter (the header counts as
  a row).
* Author and replay use the same canonical naming. Reviewed, exact, range
  and driver failure cleanup iterate the actual private plan/record count;
  each final plan or executable is published by no-replace rename.
  No absolute-source or symlink protections are relaxed.
* Object-profile discovery and ABI roles retain their independent limits,
  including ARM/RV's then-current three-digit object-role plan and maximum
  1,000 object plan names. The later [ARM/RV object plan upgrade](../armrv-object-plan-capacity/README.md)
  removes that filename ceiling. The ordinary plan capacity is not a claim that arbitrary
  numbers of linked objects are supported. Solver work guards, memory,
  filesystem and OS exec-argument limits remain separate.

## Reproduction

The reviewed C reference is used only to generate Cao source during
development. Native tool rebuilding uses the actual matching Cao tools:
x64's existing source-built `cao-workspace-stream` reconstructs replay/range
in compiler-checked chunks; the standard driver source is directly compiled
and its emitter executed. ARM64/RISC-V64 use the prior and newly reconstructed
native Cao-emitter decoders for the same source files, with matching QEMU
when actual hardware is unavailable.

```sh
bash verification/csp1-plan-capacity/build-reference.sh /abs/zig /abs/reference
python3 verification/csp1-plan-capacity/verify.py x64 SDK_X64 MANAGER_X64 QEMU_DIR x64.json --count 4098 --boundaries --direct-author
python3 verification/csp1-plan-capacity/verify.py arm64 SDK_ARM64 MANAGER_ARM64 QEMU_DIR arm64.json --capture-positive ARM_FIXTURE
python3 verification/csp1-plan-capacity/verify.py riscv64 SDK_RISCV64 MANAGER_RISCV64 QEMU_DIR riscv64.json --capture-positive RV_FIXTURE
python3 verification/csp1-plan-capacity/verify-cross-author.py arm64 SDK_ARM64 QEMU_DIR ARM_FIXTURE arm64-author.json
python3 verification/csp1-plan-capacity/verify-cross-author.py riscv64 SDK_RISCV64 QEMU_DIR RV_FIXTURE riscv64-author.json
```

SDK paths contain the native replay, range, build, compiler, integrity
executables as in the existing source-lock graph verification. The tests
generate two real packages with eight distinct files and ordered repeated
use rows; independently reconstruct the approved lock, check every path and
digest in the exported plan, and execute the generated application. At the
largest profile they build exact, ranged and reviewed bundles, compare all
plan/lock bytes and executable bytes, and exercise late malformed and
tampered records, digest failures, symlinks, occupied output and cleanup after
compilation failure. The x64 explicit author's late failure is checked after
more than 1,000 snapshot copies.

This is an ordinary source replay change, not a new linker/ABI implementation.
Linux ARM64/RISC-V64 execution is under QEMU-user. Four Zig manager targets
are independently compiled twice; Windows manager is cross-built only.

## Verified results

| Platform | Ordered fragment snapshots | Plan bytes | Dependency lock bytes |
|---|---:|---:|---:|
| x86-64 Linux | 4,098 | 266,375 | 371,553 |
| ARM64 Linux (QEMU) | 1,026 | 66,695 | 93,318 |
| RISC-V64 Linux (QEMU) | 1,026 | 66,695 | 93,318 |

Each large case uses eight distinct package fragment files and genuinely
materializes every ordered snapshot. Default export, standalone replay,
exact, range and reviewed source builds produce exact plans and locks and
byte-identical applications that print 1. The x64 test also runs 127, 128,
129 and 1,000 fragments, native direct author plus replay at 4,098,
and 11 explicit rejection/cleanup cases. Cross-target tests verify 10
rejections each. The final Zig manager emits precisely the independently
verified 1,026-row plan on both cross targets, and corresponding native
direct author/replay is tested independently. The original small source
graph test passes both format versions (38 refusals per target), x64 SDK
entry and eight-object managed ABI checks pass; ARM/RV seven-object
declaration-driven ABI smoke checks retain existing object limits.

Nine source-rebuilt native plan tools match their independent development
reference and both generations; x64 actually self-rebuilds the unchanged
compiler twice and re-emits the changed tools with the matching compiler
and existing source-built stream helper. ARM/RV retained compiler products
are used in matching QEMU, and their earlier native decoder rebuilds
reproduce the changed tools from complete Cao source in two generations.
No new target-native ARM/RV full compiler self-rebuild is claimed.
