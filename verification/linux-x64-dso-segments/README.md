# Linux x64 loader-view program header and dynamic table capacity

The native bound driver accepts the actual file-backed ordinary ELF64 program
header table and dynamic table instead of fixed 256-row and 64 KiB quotas.
The program-header count uses the ordinary U16 field, with its full byte span
checked before reading any row. Extended PN_XNUM is explicitly unsupported
because it relies on section zero; it is not treated as an ordinary count.
The dynamic table must have a nonzero integral 16-byte record count, fit its
memory extent, have an exact unique file-backed PT_LOAD interpretation, and
contain DT_NULL. Existing duplicate-tag and symbol/string/hash validation
continues. No public lock or import format changes.

GNU as and ld construct real DSOs with 256/257 program header rows and
65,536/65,552 dynamic bytes, then a 300-row, 131,072-byte combined case.
PT_DYNAMIC occupies the final row. In the combined case the fixture moves
the actual linked dynamic entries past 4,097 DT_DEBUG entries in the
file-backed padding; the loader reaches the real SONAME and symbol/hash
metadata after the former byte boundary. Section-header references are
removed. All four DSOs are loaded and called by native linked applications.
Raw and pinned discovery produce byte-identical explicit-link outputs,
result 9a06ffff. The old implementation accepts the exact boundary and
rejects all three larger cases. Fourteen malformed table and mapping
categories are rejected without output. The largest case also runs
through native locked workspace and caolib raw/pinned build paths.
See acceptance.json for focused evidence.

GNU tools generate fixtures only; the driver is rebuilt from Cao source
independently by both native SDK generations. This is not support for
arbitrary ELF extended numbering, arbitrary dynamic tags, or unrelated
ET_REL and output-image capacities.
