# caolib and Linux registry scanner dynamic capacity

The default Zig caolib registry now reads the actual regular-file snapshot
and verifies EOF before parsing. Its exact identity (name plus full version)
and path indices replace repeated whole-candidate scans. Registry audit
retains its distinct treatment of duplicate copies, conflicting copies and
aliases. With an enabled matching Linux Cao registry scanner, the manager
derives the receipt size from the actual row count and checks each returned
identity, version text and path against the raw row, with no missing or extra
rows allowed.

All three Linux scanner emitters share a freestanding development reference.
The input grows geometrically only with actual data (mmap/mremap with
checked arithmetic), the typed receipt is sized from actual bytes and rows,
and duplicate indices use full string equality. No output is written before
complete validation. The A9 and CAC1/AA protocols do not change. The ARM64 ELF
retains 64 KiB segment alignment. C and Zig are development build tools; the
released native scanner is reconstructed from Cao source.

Scope: default registry ingestion (all manager targets) and the independent
Linux registry gate only at this milestone. The default caolib selected-graph
limit (48 packages) was later removed in [the graph iteration](../caolib-graph-capacity/README.md).
Explicit rows
and target/ABI fields, 128 constraint batch, independent experimental
CDP1 solver (16 slots and 32 candidates), and search guard were not removed in this release. CDP1 was subsequently replaced by CDP2.
Standalone x64 native replay/range and package authoring have separate limits.

## Reproduction

Use Zig 0.17.1, Linux x64 and matching QEMU-user for ARM64/RISC-V64. Set
absolute paths to the prior immutable manager and scanner products, the
workspace native profile (seven source/tools/workspace-*.cao binaries per
target), and the independently retained previous compiler pairs. The
development C source can be rebuilt with:

    bash verification/caolib-registry-capacity/build-reference.sh ABS_ZIG ABS_REFS
    python3 verification/caolib-registry-capacity/rebuild.py ABS_QEMU ABS_COMPILER_PAIRS ABS_REFS ABS_PRODUCTS

Each Cao-source chunk is compiled and executed by both exact prior compiler
generations. For ARM64/RISC-V64 compare the official SDK's direct decoder
against the same bytes. The test manager itself is a Zig artifact,
not a self-hosted compiler. To reproduce the actual large registry path:

    python3 verification/caolib-registry-capacity/verify.py ABS_MANAGERS ABS_QEMU registry.json --baseline-managers ABS_OLD_MANAGERS --native-profile ABS_PROFILE --scanners ABS_SCANNERS --baseline-scanners ABS_OLD_SCANNERS
    python3 verification/caolib-registry-capacity/verify-bound.py ABS_MANAGERS ABS_QEMU bound.json
    python3 verification/caolib-registry-capacity/verify-receipt.py ABS_X64_MANAGER ABS_X64_SCANNER ABS_PROFILE receipt-negative.json
    python3 verification/caolib-registry-capacity/benchmark.py ABS_OLD_SCANNERS ABS_SCANNERS ABS_QEMU benchmark.json

The scanner-only regression is verification/workspace-registry/verify.py
with each target executable and optional matching QEMU binary. It covers
independent typed SemVer oracles, 85 framing negatives, 128 constraint
batch sizes, exact registry streams crossing the old 128 and 64 KiB
boundaries, and 16,384 rows (>1 MiB). The 16,384-row result is metadata
transport, not a 16,384-package dependency graph.

## Verified results

- Registry CLI: real 128, 129 and 1,024 candidate source packages on each Linux
  architecture, including 85,885-byte registries. Both default and matching
  native-gated paths create byte-identical locks, verify, build and execute
  the application; the last provider version 1.0.1023 is selected. The
  predecessor accepted 128 with the same lock and refused 129/1,024.
  Eight strict negatives per target and audit payload/path conflict checks,
  including a real x64 1,024-package dedup directory, pass.
- Actual bound CLI: x64 1,024 candidate registry selects 1.0.1024 and
  executes the existing standard-library/third-party ABI calls, result
  4406ffff for input 01. ARM64/RISC-V64 independently select 1.0.1022
  and link the application, standard library and third-party provider,
  yielding decimal 42 for inputs 9 and 10. Reviewed re-execution matches
  exact image bytes; duplicates and occupied outputs are refused.
- Native receipt binding: five deliberately altered framed receipts refused
  with no partial lock, one authentic receipt accepted. Scanner tests match
  independent SemVer fixtures, all prior malformed cases and new wide inputs.
- Six matching scanner dual products, 32 independently compiled/executed
  source chunks, two additional whole-source x64 builds, all exact;
  ARM/RV official decoder matches. All three scanner binaries are distributed
  under native-toolchain/experimental/linux-*/cao-workspace-registry.
- Four caolib manager binaries compiled twice from source with separate Zig
  caches. Windows is cross-built PE only. Linux x64 ran natively; ARM/RV
  ran in QEMU-user, not physical boards.
- Previous >5 MiB source package, 1.1 MB license, >4 MiB expansion/format,
  stale locks and no-overwrite checks passed on all three Linux managers.
  Existing x64 two-object, tensor golden, GNU archive member and symbol
  selection regression passed. Other compiler/SDK products are unchanged.
- Seven alternating runs at the same 128-row workload are recorded in
  benchmark.json with host-observed elapsed time and peak RSS. Runtime
  latency includes the process launcher and QEMU where applicable; it does
  not establish a universal speed or memory improvement.
