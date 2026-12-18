# Linux x86-64 relative tables in third-party objects

The locked static linker now accepts an optional RELA table for the
read-only section in addition to the existing executable-section table.
The target of each table is checked by section index, not section order or
name. Both tables must reference the object symbol table, and no second
table may target the same section. Read-only destinations accept only
`R_X86_64_PC32` and `R_X86_64_PC64`, with signed `S + A - P` arithmetic.
Section bounds, symbol lookup and relocation overlap remain fail-closed.
Absolute pointers, writable data, dynamic linking and ELF objects with
multiple nonempty code or read-only sections remain unsupported.

    bash verification/ro-relocations/verify.sh

The fixture reads a 32-bit displacement from a read-only table to find a
constant in a separate object, then uses a 64-bit entry in the same table to
dispatch to a function in another code section. For two, three and four
independently locked members, both `cao-bound-schedule` and
`caolib deps-exe` must generate the same executable and run it with an
empty PATH. The malformed-table fixtures are independently re-locked; an
additional check uses a stale lock. Neither failure path may leave a program.
GNU as creates the fixtures; the shipped linker is reconstructed by Cao.
The ordinary library-aware ELF path still packs provider constants with code.
The freestanding four-object path is also tested: the same table still
works when it moves to a distinct non-executable R-- page.
