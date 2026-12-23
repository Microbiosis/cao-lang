# AMD64 COFF section-definition records

The bounded Windows native provider reader accepts up to 64 total COFF
symbol-table records, including one auxiliary record for each ordinary
.text or .rdata section symbol. The entry cao_pfn may occur anywhere in
the table. Relocations can target a static section symbol plus an
in-bounds addend, or an existing named static symbol; they cannot target
auxiliary records or the designated entry. Section metadata is checked
against the actual section extent and relocation/line counts. COMDAT,
additional auxiliary layouts, external symbols, and arbitrary section
layouts remain unsupported. The informational checksum is not a security
hash; the existing object lock still hashes the whole original object.

Run verify-aux.py for direct, staged, locked, and unified workspace
builds, including malformed metadata and forbidden target rows.
verify-sdk-rebuild.py runs the same check against the second native
generation. On Linux these use the Win64 ABI harness, not Windows OS.
