# Dynamic AMD64 COFF symbol and contribution section names
This slice removes the previous artificial 63-byte limit for ordinary COFF symbol identifiers (raw CWP1/CWP2 and CMX) and CMX grouped contribution/section names. CMX symbol and section metadata now point to exact validated name slices inside the private immutable object snapshot, with an actual U32 byte length. Short inline names never require an out-of-field NUL; long names require a valid start offset within the COFF string table, a terminating NUL, a canonical long-name length of at least 9, and the established identifier/section grammar. There is no per-name copying, truncation or arbitrary length quota. The raw reader already used length slices and now removes its 63-byte rejection. Raw sections still use its existing four canonical section kinds; grouped contributions remain the CMX feature.

Name and section sorting compare the common prefix and then the complete length. Local row order, symbol lookup, COMDAT keys, exact relocation targets, section auxiliary names and stable contribution order are preserved. Internal synthetic section-record keys stay in their stable row allocation. Archive extraction retains ordinary input snapshots through scratch reuse and selection. At that stage the short-import table retained its independent 31-byte symbol/DLL record limit, [subsequently lifted in CWP9/CWPA](../win64-variable-import-names/README.md); a long ordinary COFF symbol cannot be truncated into a short-import key. CWP1–8, ABI and CWB3 layouts are unchanged.

On x64 the per-symbol metadata plus independent row index is 100 → 60 bytes, and per-section plus span records 168 → 120 bytes. The actual allocation fault tests follow the new real array dimensions, not an arbitrary threshold.

## Reproduce
`python3 -B verification/win64-coff-name-capacity/verify.py --receipt result.json --prior <previous-win64-exe-dir>`. It compares previous supported 9/31/32/63 cases and the previous rejection of >63-byte name inputs; exact raw, direct, staged, CMX archive and lock paths are exercised. The full two-generation SDK verification calls this suite. The genuine LLVM MC fixture is reproducible via `generate-llvm.py <llvm-mc>`; its actual object files are independently decoded by llvm-readobj.

- Raw RX/RW local name relocations, and CMX cross-object calls with long symbol and section names, at 63/64/65, 1,025, 65,537 and 1,048,577 bytes. The latter CMX packet is 8,389,029 bytes explicit or 8,389,097 archived; actual 2,048-byte output executes 42. Distinct A/B suffixes beyond the old limit form exact lexical groups even with reverse input ordering.
- Genuine LLVM MC 19.1.7 AMD64 COFF with 4,097-byte names and real section auxiliary rows, cross-object calls and archive extraction, exit 42. Independent LLVM reader shows all six long provider occurrences; object files and hashes are in the receipt.
- Recursive reverse archive, exact COMDAT key and semantic relocation matching, long-name ordinary symbol sharing a short-import prefix, and 4,097 locals. Fifteen negative classes include interior or invalid string offsets, unterminated/invalid late bytes, duplicate/missing symbols, section auxiliary mismatch and COMDAT differences after the old limit, invalid unused archive records, and the actual symbol-array allocation refusal.
- 1,025-byte symbol/section archive managed via native lock author, fresh/reviewed/replay and caolib author/locked yields identical 9,308-byte lock and 2,048-byte executable, exit 42. Previous valid compact names are byte-identical. 43 application cases are recorded.

## Same-input CPU/RSS benchmark
12 repetitions, prior and current native producer output checked exact. Measurements include harness process launch and have no universal speed prediction.

| Workload | Previous CPU median | Current CPU median |
|---|---:|---:|
| 16,385 local 63-byte names | 32.6735 ms | 28.7115 ms |
| 32,767 sections | 54.9385 ms | 43.8095 ms |

In the section case median peak RSS falls from 19,456 to 16,648 KiB (about 14.4%). Small 63-byte case 1.527 → 1.412 ms is launch dominated. Linux Win64 ABI harness, not Windows OS; ARM/RV matching QEMU is separate, not physical hardware. This is not arbitrary COFF support: section header decimal string-offset syntax, U32 string table and signed PE image boundaries, supported name grammar and relocation kinds, FILE metadata profile, and other supported input profiles remain independent constraints; the short-import name quota was subsequently lifted.
