# Dynamic Win64 DIR64 relocation-site and PE relocation-directory capacity

The CMX2 linker no longer reserves a 256-entry DIR64 array. It counts
potential image-address ADDR64 references in actually selected, live
COFF relocation tables, allocates the corresponding vector and carrier
tail, retains only resolved image-address claims, and heap-sorts the
actual RVAs in O(n log n) regardless of object/section order. Scalar ABS
and ADDR32NB references do not become base relocations. The CWP3/5
on-wire U32 counts and ordered four-byte site records are unchanged.
Their validation is derived from disjoint eight-byte initialized slots,
the exact input frame, and the unchanged short-import profile.

Both the linker and the independent CWP writer calculate the exact
encoded .reloc byte count from the sorted page groups (8-byte block
header, two bytes per site, ABSOLUTE padding to four-byte alignment).
They account for every resulting virtual page and raw file alignment
before output. The writer validates the actual target values against
initialized RX/writeable or valid BSS ranges, rejects overlapping and
unsorted claims, and constructs the directory before changing the
carrier payload. When the existing private frame and its guaranteed
tail fit the output, only the actual directory scratch is allocated;
otherwise the writer allocates the exact expanded payload and returns
its address to the direct, split and workspace output paths. Allocation
failure is a clean rejection. The former one-page assumption is gone;
the signed <2 GiB loaded PE model and U32 formats remain.

## Acceptance

An independent COFF author creates distinct RX/RO/RW objects in an
order requiring claim sorting. The application reads pointers in the
first RO and last RW sites, dereferences the actual values (19 and 23),
and returns 42. CWP5 additionally calls a real imported abs thunk.
The oracle compares every encoded claim, every exact target address,
every .reloc page block and raw padding byte against independently
generated results. Preferred and alternate load bases run with section
protections in the Linux Win64 ABI harness.

- 255/256/257 sites: prior release outputs byte-identical up to the old
  boundary, prior refuses 257; new accepts and runs all.
- 65,537 dense claims across two objects (65,535 and 2 ordinary COFF
  relocations) in both CWP3 and CWP5, actual directory 132,116 bytes,
  PE 659,968 bytes and exit 42. A second CWP5 case has 131,070
  claims (65,535 in each of two reverse-ordered RO/RW objects),
  directory 264,200 bytes, PE 1,315,840 bytes and exit 42.
- 4,097 sparse claims on 4,097 distinct pages, directory 49,164 bytes,
  real PE 16,825,856 bytes and exit 42, exact expanded output allocation.
- 1,025 sparse combined claims, five actual manifest-selected records,
  lock 4,201,658 bytes and PE 4,206,080 bytes. Native fresh/reviewed/
  replay and explicit caolib author/locked match; exit 42.
- A four-page .reloc directory near 2 GiB accepts exactly 0x7ffff000
  loaded bytes; one additional byte of BSS is refused by both linker
  and writer (layout-only, not executed).
- Fourteen distinct refusal categories include bad frame/count,
  overlap, order, targets, combined counts, lock tamper, vector and
  exact expanded output allocation failure.
- Small equal workload measured 12 times per release, including
  startup and writing; no isolated speedup claim. New large cases
  measured separately. See performance.json.

At that milestone the independent unwind row quota remained; the
[subsequent CWP6 upgrade](../win64-unwind-capacity/README.md) removed it.
Independent remaining limits include six short imports and the
fixed-only non-handler unwind profile, 16 input sections per COFF object,
ordinary U16 relocation count per input section (no overflow records),
archive and ABI constraints. No language instruction or CWP/CWB version
change. Win64 tests run in a Linux ABI harness, not native Windows OS;
ARM64 and RISC-V regressions use matching QEMU, not physical boards.

Run:
```sh
python3 verification/win64-dir64-capacity/verify.py --receipt /tmp/dir64.json
python3 verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/sdk.json
```
