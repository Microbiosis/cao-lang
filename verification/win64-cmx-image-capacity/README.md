# Dynamic ordinary CMX1 multi-object image

Ordinary fixed-address CMX1 no longer reserves a fixed 64 KiB linked
image or imposes a 65,534-byte section / COMMON contribution quota.
After archive extraction and COMDAT selection, the selected sections are
grouped and aligned, planned in 64-bit arithmetic, and checked with the
same PE32+ layout validation as the raw COFF paths. At this milestone only the exact
carrier header plus initialized RX/RW bytes were allocated; BSS and
tentative COMMON storage extend the virtual image without occupying the
file or the linker's carrier allocation. The existing signed 2 GiB
aligned RVA model, U32 frame representation, actual file spans,
relocation target ranges and signed REL32 displacements remain checks.
The former +/-128 KiB independent relocation addend quota has been
removed for the ordinary image: addends are checked against the U32
target model before arithmetic, and must remain in the defining section.
Standalone output uses validated 64 KiB write chunks. CWP1/CWP2 and CWB3
are byte-compatible; there is no new language instruction or ABI.

At this milestone CWP3/4/5/6 still had independent limits; the
[subsequent feature layout upgrade](../win64-feature-image-capacity/README.md)
removed them and explicitly allocates writer tail room.
Other independent limits (16 input sections per object, ordinary U16
relocation count with no overflow records, six short imports, bounded
archive candidate counts, unwind rows and ASLR sites) remain. This is
not an arbitrary Win64 linker or a claim of unlimited memory.

The independent test constructs actual distinct COFF objects. The entry
jumps to a second object's distant code, reads a third object's distant
RO data using a greater-than-128 KiB relocation addend, increments a
fourth object's RW data and checks/writes/reads a fifth object's BSS.
It compares every carrier byte to an independent layout oracle and
checks PE sizes, alignment and section protection. The largest mixed
case uses 2,097,153 bytes of text, 1,048,577 RO, 1,048,579 initialized RW,
and 16,777,219 BSS; 4,194,889-byte CMX1 packet, 4,196,864-byte PE,
20,987,904-byte virtual image, exit 27. It also tests CWP1 separately,
65,535/65,536/65,537 image boundaries and old per-section boundaries,
large COMMON, archive selection of four large live members, file-backed
and actual manifest-selected objects, direct and staged, CWB3
author/locked, caolib, reviewed and replay. Exact previous release
comparisons preserve small valid output bytes. The near-2-GiB BSS case
is only a header/layout check (not executed); one additional byte is
refused. Malformed spans, overflow, bad relocations, the then-bounded
CMX2 feature case, tamper, snapshot and exact image allocation failures
are clean refusals.

Run:
```sh
python3 verification/win64-cmx-image-capacity/verify.py --receipt /tmp/cmx-image.json
python3 verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/win-sdk.json
```

See acceptance.json, sdk-rebuild.json and cross-regression.txt.
The Win64 tests used the Linux Win64 ABI harness, not genuine Windows OS.
ARM64/RISC-V64 ran matching QEMU, not physical boards. Linux x64 uses
exact unchanged previously source-rebuilt tool pairs with fresh runtime
regressions.
