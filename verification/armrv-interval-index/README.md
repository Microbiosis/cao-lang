# ARM64 / RISC-V64 symbol interval indexing

The CBL3 native linker retains original ELF symbol IDs, import/export order,
weak/COMMON resolution, named extents, and the ABI and lock format. Instead
of comparing every named extent against every earlier extent, it heap-sorts
an independent index by (merged pool, offset), and rejects overlap by an
adjacent sweep. Since all extents are positive and proven disjoint within
each pool, a relocation origin belongs to at most one interval. Its
predecessor is found by binary search and checked for complete containment,
including the complete normalized width of address pairs. The fixed ABI
entry is still checked separately. Gaps, pool boundary, end-of-symbol,
section bounds and malformed symbol tables retain their previous rejection
behavior.

The previous symbol-name key arrays become the two extent-order arrays after
weak references are constructed. Scratch and permanent records have no
additional allocated bytes. The extent work changes from quadratic in
symbol count and repeated linear scans per relocation to bounded O(S log S)
validation and O(log S) origin lookup. This is not a complexity claim for
the entire linker. Existing selected-object and archive-member limits remain.

The independent [symbol-order regression](intervals.json) tests 1, 32, 512,
and 2,048 functional extents and 1, 32, 512, and 2,048 named pointer cells
in each of two independent pools. Global ELF rows are shuffled and relocation
IDs are remapped. Exact old/new CBL3 and ELF outputs, actual application
output, duplicate/overlapping intervals, fixed entry collision, insufficient
pair extent and short pointer origin rejection are verified. All eight
cases and eight shuffled variants pass on each corresponding QEMU-user
target, with sixteen negative author/locked-link checks per target.

For identical 2,048-function inputs, median QEMU host CPU time across
seven alternating runs falls from 132.264 to 57.466 ms on ARM64 and
302.562 to 147.806 ms on RV64. For 4,096 named pointer cells in two pools,
341.644 to 65.370 ms and 285.611 to 110.425 ms respectively. RSS is unchanged
within three comparisons, with 128 KiB less for RV64 functions. These are
actual emulator process CPU/RSS observations, not physical device timings.
Tool images grow from 24,008 to 24,424 bytes and 29,232 to 29,800 bytes.

```sh
python3 verification/armrv-interval-index/verify.py QEMU_DIR --clang CLANG --baseline PRIOR_LINKERS --receipt /tmp/intervals.json
```

See also the prior [relocation site index](../armrv-reloc-index/README.md).

## Cross-target reconstruction and regression

All [138 exact source chunks](dual-rebuild.json) were compiled with both
already independently verified compiler generations on their corresponding
QEMU-user targets; the four outputs equal the official native decoders
and the distributed references byte-for-byte. [Static stack and allocation
measurement](memory.json) shows the 6,448-byte main frame stays constant;
the new index helper uses 64/80 bytes, its sift helper 96 bytes, and the
containment helper has zero static frame. [Unchanged SDK hashes](sdk-reuse.json)
retain the preceding exact cross-target reconstruction and manager receipts.

[27 existing symbol profiles and 36 negative checks per target](indexed-regression.json),
[raw site and pairing regressions](reloc-regression.json),
[52 direct profiles](direct-regression.json), [three old lock suites](legacy.json),
wide [CBL3](armrv-wide-cbl3.json), [CMR1](armrv-wide-cmr1.json),
[objects](armrv-wide-object.json) and [pools](armrv-dynamic-pools.json)
passed. The real native and caolib [wide-object](objects-managed.json) and
[wide-pool](pools-managed.json) author/reviewed paths passed, including old
locks and malformed input refusal. ARM64 and RV64 each passed 1,962
linear algebra comparisons ([ARM64](arm64-linalg.json), [RV64](riscv64-linalg.json)),
including provider and library version changes and old locks.
The unchanged x64 SDK pair completed [40 workspace](x64-workspace.json) and
[25 link](x64-link.json) profiles.

[Both high-count managed suites](managed.json) exercised 128 imports and
256 raw RELA rows through native and caolib author/reviewed paths,
automatic discovery, 147 → 148 → 147 upgrade/old-lock replay, and the
unused high-import mutation refused without an output. No new physical
ARM/RISC-V or native Windows OS acceptance is claimed.
