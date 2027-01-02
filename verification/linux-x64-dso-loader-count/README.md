# Linux x64 loader-view dynamic symbol and version definition capacity

The source-built bound driver derives the dynamic symbol extent from the
actual file-backed PT_LOAD mapping, GNU hash bucket/chain words or SysV hash
U32 count. GNU and SysV counts must agree when both are present. The previous
65,536-symbol/bucket/bloom limit is removed; U32 indices, mapped spans,
GNU bloom shape and chain termination, and SysV index validity govern
acceptance. Dynamic string/symbol spans are validated before searching.
Section headers remain unnecessary.

Version definitions no longer have the arbitrary 2,048-definition limit.
The actual mapped span and 15-bit ELF version index namespace bound the
records. Validate the forward definition and auxiliary chains and names
once, rejecting invalid or duplicate indices; use the validated index for
exact matching. This changes no public lock or import format. The lookup
table has the 32,768 slots representable by the ELF index field, released
after each library; it is not a quota on unrelated imports.

Fixture: GNU as/ld independently generates real DSOs with 300,001 dynamic
symbol rows each, GNU-only, SysV-only and both hash formats. The actual
symbol row 300,000 is referenced and called by the native generated ELF,
with section-header references stripped. The largest DSO is 23,734,440
bytes. A real version script generates 2,052 definitions, including an
export at version index 2,052; compare raw/pinned output with a separately
built single-version DSO (the public explicit form is intentionally
unversioned). All four apps produce `9a06ffff`. Raw/pin/explicit or
single-version oracle outputs agree exactly; previous loader refuses the
large fixtures. Native locked workspace and caolib raw/pin also agree for
the large both-hash and high-version cases. Nineteen malformed hash and
version categories reject without publishing output. See acceptance.json.

Build both generations from the changed Cao source and rerun the public
link and native workspace suites; GNU tools construct fixtures only.
This is Linux x86-64 loader discovery; unrelated ET_REL section count,
dynamic segment count/size, import-name and per-version output constraints
are not removed here. Windows ABI and ARM/RISC-V QEMU evidence is not
physical Windows or board validation.
