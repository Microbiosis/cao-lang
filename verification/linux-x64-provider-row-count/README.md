# Raw single-provider ELF symbol and relocation capacity

Linux x86-64 removes the fixed 43,690-symbol and 43,690-RELA row quotas
through the raw locked single-provider path. Native section framing
validates and counts the actual selected rows before allocating exactly
the framed length, then emits the validated records. The dispatcher
snapshots the actual sealed symbol receipt and allocates the exact
patch reply. The native relocation planner allocates normalized raw
rows and output patches by verified count; the compose stage checks
the declared patch count against the actual image and complete frame.
U32 raw/frame/image representation, actual file spans, independent
record counts, non-overlap, valid symbol/section indices and existing
PC32/PLT32 type/addend rules are retained. The old independent U16
relocation symbol index is now full U32 from ELF64 r_info.

The private pure Cao RELA receipt changes from 11 to 13 bytes per
record (U32 site, U8 type, U32 symbol index, I32 addend), plus A8. The
supervisor checks the exact 13-byte receipt count against the raw
25-byte framed rows. Old 11-byte receipts fail; private consumers
must be rebuilt together. The CSE5/6, CRP4/5 and CPO3 packet fields,
public package/object locks, language and ABI do not change.

GNU as constructs seven real fixtures, including exact 43,690
boundary, independent symbol/RELA above-boundary cases and independent
large cases. Largest: 70,011 actual symbols, 70,000 actual relocations,
4,411,312 bytes, live symbol ordinal 70,010 (> U16); 69,998 rodata PC32
address cells are populated and the last is dereferenced in executed
provider code. Equal relocation layouts with different symbol counts
produce byte-identical executables, all returning 0c06ffff. Old SDK
accepts the exact boundary and rejects the larger cases. The combined
case also runs through the real native dependency lock and caolib
single-provider entry. Ten negative categories reject, including
high invalid ordinal, overlapping patch, old 11-byte receipt and
stale object lock. See acceptance.json.

Both independent previous SDK generations rebuild five native drivers
and the pure Cao RELA reader from source; GNU tools generate fixtures
only. This does not imply support for arbitrary relocation types,
extended ELF section numbering, or removing the actual U32 frame/image
and signed PC-relative displacement limits.
