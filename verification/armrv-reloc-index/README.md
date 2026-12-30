# ARM64 / RISC-V64 relocation site indexing

This generation removes the repeated full-table scans from raw relocation
pairing and occupancy validation in the native CBL3 linker. The original
RELA order is retained for emitted fixup records, object selection, and
lock/replay semantics.

- Sort a temporary U32 index of primary relocation sites with bounded
  heapsort. Validate nonoverlapping intervals in a single ordered sweep.
  A normalized address pair occupies the *two* four-byte instructions, not
  its intervening span; a shared high is represented by one raw row.
  RISC-V RELAX metadata retains the exact previous adjacency and primary
  requirements and is excluded from occupancy only after those checks.
- Each original initialized section has at most one RELA table, and the
  checked merged section ranges are disjoint. Thus local raw occupancy
  proves the global normalized occupancy previously checked by quadratic
  loops across categories. Code and initialized data have distinct validated
  widths (including 8-byte CALL, 2-byte RVC, and 4/8-byte data cells).
- AArch64 tracks the nearest preceding canonical high for each of 32
  registers during the sorted site sweep. RISC-V binary-searches the exact
  local AUIPC label's raw site. The final consumer index per high preserves
  the prior register-clobber rule. GOT relaxation remains restricted to
  the one canonical adjacent same-register consumer; low-distance U16,
  symbol/addend, register and instruction checks still apply.

For a relocation table with R primary rows and at most R raw rows plus
RELAX hints, the occupancy and pairing portion is O(R log R) (bounded
heapsort plus RISC-V binary searches, or AArch64 linear pairing after sort).
No claim is made that all linker work is O(R log R): function/data symbol
interval checks and containment, archive selection, and other stages remain
independent. Existing ABI/CBL3/CMR1 formats and object-count limits are unchanged.

Additional scratch is 8 bytes per *peak raw RELA row* in one table, not per
image byte or total object size. Scratch is released after parsing; persistent
records and layouts remain unchanged. [Static measurement](memory.json):
main stack frame stays 6,448 bytes on both targets; the added site index
helper has a 112-byte static frame. Tool image sizes decrease from 25,048 to
24,008 bytes (ARM64) and 30,176 to 29,232 bytes (RV64).

The earlier [1,024 permuted-name regression](indexed-symbol-regression.json)
checks the actual old and new CBL3 and ELF outputs. CPU-time medians for
seven alternating repetitions of the identical input fall from 117.877 to
34.812 ms on ARM64 and from 340.133 to 33.833 ms on RV64. The nine-pair
[small fixture](small.json) rises from 11.929 to 12.628 ms and 9.508 to
10.032 ms respectively; QEMU host RSS medians are identical within each
comparison. These are host emulator process measurements, not native
hardware timings, and the small/large tradeoff is explicit.

```sh
python3 verification/armrv-reloc-index/verify.py QEMU_DIR --clang CLANG --baseline PRIOR_LINKERS --receipt /tmp/reloc.json
```

`verify.py` independently assembles repeated same-symbol address loads,
shared highs and initialized pointer data, with 1/64/512/2048 consumers and
scrambled raw row order. The exact lock records and linked output are compared
with the previous actual linker, then the final target image is run in QEMU.
Duplicate, out-of-range, overlapping or malformed high/low sites must refuse
without output. Existing shared-high, interleaved, RELAX and RVC tests retain
their specific valid/invalid cases. The original indexed-symbol regression
also checks 27 positive and 36 negative cases per target.

[New site-order regression](reloc-index.json) passes 12 base cases and all
12 permuted variants per target, with 12 negative checks each (author and
locked-link refusals counted separately). The 2,048 independent-pair case
contains 4,096 primary RELA rows with only one imported data symbol, isolating
pairing from symbol-name count. On seven alternating identical shuffled inputs,
ARM64 median host CPU 754.727 → 28.415 ms (-96.2%), RV64 5,039.601 →
97.528 ms (-98.1%). For 2,048 consumers sharing one high, ARM64
491.899 → 24.420 ms and RV64 1,489.962 → 52.725 ms. For 2,048 initialized
pointer cells, ARM64 65.171 → 25.784 ms; RV64 46.484 → 49.106 ms, a small
regression. All exact images and real target output match; RSS medians are
unchanged within each pair. Timings include QEMU-user and actual native
linking work, not physical hardware performance.

## Reconstruction and integration

All [136 actual source chunks](dual-rebuild.json) were compiled by the two
matching target compiler generations from the previous exact release and
executed under matching QEMU-user. The four reconstructed tools match
both the official native decoder and the distributed development reference
byte-for-byte. [Unchanged SDK products and compilers](sdk-reuse.json) match
the preceding independently accepted generation receipts; no new physical
ARM/RISC-V or Windows OS verification is claimed.

Full acceptance includes [52 direct profiles](direct-regression.json),
[three older lock suites](legacy.json), wide CBL3/CMR1/object/loaded-pool
regressions, both native and caolib reviewed package paths for wide objects and
pools, [ARM64](arm64-linalg.json) and [RV64](riscv64-linalg.json) each 1,962
real linear algebra comparisons with version and provider changes and old-lock
replay. [40 x64 workspace configurations](x64-workspace.json) and [25 x64
link configurations](x64-link.json) passed using the verified unchanged SDK
pair. The new high-count managed test completes 128 imports and 256 raw RELA
rows through native and caolib author/reviewed paths, automatic discovery,
147 → 148 → 147 old-lock replay and no-output rejection of an unused high
import on [ARM64](arm64-managed.json) and [RV64](riscv64-managed.json).
