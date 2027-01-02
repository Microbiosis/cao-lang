# Ordinary ELF section capacity of the raw single-provider chain

Linux x86-64 now validates actual ordinary ELF section counts (4 through
0xfeff), not the former 256 rows. This is the separate raw locked
--native-bound --provider-object transaction, not the multi-object prelink
path previously upgraded. The header receipt is now nine bytes (U32 table
offset, U16 count, U16 section-name index, A8). Eight-byte receipts are
rejected by the producer/consumer gate; scripts using private receipts
must regenerate them with the new SDK. The pure Cao symbol preflight
accepts all ordinary nonzero U16 section indices below SHN_LORESERVE
and SHN_ABS; other reserved ordinals remain unsupported. Existing CSM1,
CSE5/6, CRP4/5 and CPO3 field formats remain; their count checks and
actual allocations are synchronized.

Raw section framing, metadata snapshots, compact offsets and normalized
maps allocate by observed file/count rather than fixed section quotas.
The layout stage collects nonempty file-backed intervals into a separate
count-sized array, heapsorts packed endpoint pairs and rejects overlap
using adjacent intervals. This replaces quadratic prior-section scans.
It preserves exact file spans, alignments, accepted section-type flags,
map offsets, ABI and relocation rules. The then-independent 43,690 symbol/relocation
row limits were later removed; U32 raw/image fields, section-kind and alignment restrictions
remain. Extended ELF numbering is not supported.

GNU as generates actual section tables with 255, 256, 257, 1,024 and
65,279 sections, using nonempty 16-byte nonallocatable sections. The
largest ELF is 5,940,856 bytes; live code/relocation target is section
65,273, symbol table 65,276, name-table index 65,278. The independent
Cao preflight handles a 4,243,136-byte framed table and 3,394,509-byte
fact receipt; the full locked provider builds and runs with identical
executable bytes and output 0c06ffff. Old SDK accepts up to 256 and
rejects larger fixtures. The maximum ordinary count also runs through
a native workspace dependency lock and the caolib single-provider
build. Reordered distinct file intervals produce identical output.
Eleven negative categories including a true GNU-as extended-numbering
object, late nonallocatable overlap, and old receipt reject without
publishing output. See acceptance.json.

All runtime emitters are rebuilt from their Cao sources by both preceding
SDK generations; GNU tools only synthesize verified reference fixtures.
