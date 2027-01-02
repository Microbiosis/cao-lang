# Linux x86-64 explicit dynamic import count

The formal locked explicit route (`--dynamic SONAME SYMBOL`) now derives
the import array and offset vector from actual argument count, including
the native schedule, two/three/four/many-object driver, workspace entry
and caolib. The prelinker's real symbol and relocation table spans
replace the former 256-row count guards. Each row remains validated
against actual file extents and target relocation/address constraints.

The prelinker preserves the 18-byte function and 148-byte object marker
spans. The first eight use the exact prior markers. Higher indices use
UD2 + 12-byte distinct prefix + U32 index (zero based). Thus a 257th
import does not wrap back to a first-row marker. The final writer verifies
each expected marker exactly once; rejects wrong/missing/duplicate
indices and checks the actual displacement or initialized writable claim.

The ELF writer retains byte-for-byte legacy image layout for <=8 imports.
For larger inputs actual strings, dynamic symbols, SysV hash buckets and
chains, RELA, optional VERSYM/VERNEED, dynamic tags, and GOT slots determine
the layout and allocations. A dense version-ID namespace avoids wasting
the genuine ELF 15-bit version-index space on unversioned entries.
File snapshot is expanded with mremap to the actual calculated image;
all target bounds, zero/overlap claims and REL32 representability remain
checked. Existing per-import 32 object claims and supported relocation
types are independent limits; ELF version IDs, execve argument size,
address range and available resources also remain real limits.

Tests use independently assembled ET_RELs and real GNU ELF shared
libraries. Native 8 imports reproduce prior bytes, and prior tool rejects
9; new builds execute 8, 9, 257 and 1,025 functions; up to 257 distinct
DT_NEEDED entries; every expected GLOB_DAT symbol is checked by readelf.
Fresh native explicit locked workspace and caolib produce the same
151,720-byte 1,025-import / 257-DSO executable and result as direct build.
Independent writer test checks 33 real versioned DSOs, high-index object
GOT claim, loader execution with exit 33, and malformed marker/claim
refusals. No change to public object locks or ABI.

This slice removes the explicit route's count limit. Automatic DSO
discovery (`--shared`, `--shared-pin`), declaration-driven DSO discovery,
and their combination-lock tables still have the separate eight-slot
budget. Their expansion is the next slice; this is not a claim that all
dynamic linking limitations are gone.

Twelve alternating runs of the same eight-import writer input gave
median CPU 0.160 ms (prior) / 0.1785 ms (new), exact output bytes;
the new 1,025-import writer measured 1.3705 ms. These are short
process measurements, not universal speedups; kernel RSS sampling on
such fast tasks is not reliable. The entire native linker is not timed
by this isolated writer measurement.

The separate automatic/declared eight-slot budget described above is superseded by the [automatic DSO count upgrade](../linux-x64-auto-dso-count/README.md).
