# Dynamic Win64 feature image layouts

The selected RX, initialized RW, BSS and COMMON contributions in CMX1/2
use one checked 64-bit layout; CWP3 (ASLR), CWP4 (imports), CWP5 (combined)
and CWP6 (unwind) no longer impose the old 64 KiB linked image,
65,534-byte contribution, or +/-128 KiB relocation-addend quota.
The same layout is independently checked by the CWP-to-PE writer.
At this milestone ASLR and unwind each reserved a single additional virtual page: the
then-existing 256 DIR64 sites can require at most 256 separate twelve-byte
page blocks, while the existing 256 unwind rows occupy at most 3,072
bytes. The expanded header is included before any narrowing; the
signed 2 GiB aligned image model and U32 frames remain enforced.
The fixed short-import table stays in the original .idata page.

The linker allocates selected initialized file bytes and bounded metadata
plus explicit 4 KiB writer tail room, so in-place section padding and
metadata movement do not rely on VirtualAlloc's implicit page rounding.
BSS and COMMON consume only virtual extent. Relocations retain exact
target contribution bounds and signed REL32 checking. Existing small
valid frames and images remain byte-identical, no CWP/CWB/ABI revision.

Acceptance:
- CWP3: 1,049,149-byte packet with a greater-than-128 KiB data addend,
  1,051,648-byte PE, exit 8; large COMMON also executed at preferred and
  alternate bases. 256 distinct DIR64 page blocks (3,072 bytes) execute
  with exit 11; 257 sites rejected. Near-2-GiB boundary includes the
  extra relocation page, and one byte over is refused.
- CWP4/5: seven actual records, 4,195,549-byte packet, 4,197,888-byte PE
  and 20,992,000-byte loaded image. Cross-object call spans over 1 MiB,
  IAT and direct thunk calls work, real RO/RW pointer sites 3,154,248
  and 4,206,600 are relocated at alternate base. Exit 42. Independent
  staged/direct, explicit lock, native manifest author/review/replay and
  caolib explicit author/locked build produce the same executable.
- CWP6: real LLVM unwind objects plus 2,097,153-byte code and 1,048,579
  initialized-data contributions yield 3,149,312-byte PE, .pdata RVA
  3,162,112 and exit 53. All original sorted unwind records preserved.
  Near-2-GiB arithmetic accounts for the .pdata page, and one byte over
  is refused. Near-boundary cases are layout-only, not executed.
- The original small CWP3–6 outputs were compared to the parent release.

The [subsequent DIR64 metadata upgrade](../win64-dir64-capacity/README.md)
removed the 256-site cap and now reserves the exact encoded directory.
At that milestone 256 unwind rows remained; the
[subsequent CWP6 upgrade](../win64-unwind-capacity/README.md) removed the quota.
Other independent metadata limits remain: six short imports
and name area, fixed-only
unwind profile, 16 input sections per object, U16 COFF relocations
(no extended overflow table), archive limitations and exact ABI.
This is not unlimited memory or general Windows linkage. Tests use the
Linux Win64 ABI harness, not the Windows OS unwinder/loader; ARM/RISC-V
use corresponding QEMU, not physical boards. No compiler instructions
or language/ABI formats are changed.

Run the focused tests:
```sh
python3 verification/win64-cmx-image-capacity/verify.py --receipt /tmp/cmx.json
python3 verification/fixtures/win64-coff-provider/verify-import-aslr.py
python3 verification/fixtures/win64-coff-provider/verify-unwind.py --receipt /tmp/unwind.json
python3 verification/fixtures/win64-coff-provider/verify-common.py --receipt /tmp/common.json
python3 verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/win-sdk.json
```
