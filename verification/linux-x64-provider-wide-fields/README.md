# Raw x86-64 ELF preflight: wide fields

The directly compiled Cao header, symbol and RELA readers now return full
U32 section-table file offsets, symbol-name offsets and relocation positions.
At this milestone the private header receipt was 8 bytes (now 9 bytes
with a full U16 section-name index, see ../linux-x64-provider-section-count/README.md);
symbol rows are 24 bytes, and RELA
rows were 11 bytes (now 13 bytes with U32 symbol index; see
../linux-x64-provider-row-count/README.md). The original ELF64 offset fields remain checked for a
zero high dword, because the provider transaction represents raw length
and locations in U32. Symbol section/visibility, accepted PC32/PLT32
types, nonzero symbol index, sign extension and PLT32 addend still apply.
The native scheduler validates the independent RELA receipt count and final
seal against the actual framed rows before entering the main transaction.
CSE5/CRP4 are the compact layout versions; CSE6/CRP5 are their widened
explicit-layout forms. Old frame tags and old 7-byte header receipts are
not accepted. Rebuild the complete native SDK as a coordinated upgrade.
This does not change application language syntax, package locks or public ABI;
it does not remove the remaining U32 frame/image and relocation/ABI limits.
The independent ARM/RISC-V historical header tools are not altered.

generate.py emits ordinary Cao16 instructions for the three readable byte-tape
validators; it is a development generator only. The native compiler executes
the checked-in Cao source without Python or foreign runtime code. verify.py
runs positive/negative boundary receipts plus a real 33,555,852-byte locked
ELF with section header at 16,777,944, high relocation at 16,777,356 and
actual live symbol-name offset at or above 16,777,217. It links through the
ordinary --native-bound --provider-object entry, executes and compares
reviewed builds, and exercises changed bytes, invalid high-header/site/name
and missing preflight record rejection. GNU as is a fixture generator only.

The [acceptance receipt](acceptance.json) records the fresh 86/23 native
source generation pairs, the complete link and workspace replay, matching
ARM64/RISC-V64 QEMU parser executions, and Win64 cross-build/ABI scope.
