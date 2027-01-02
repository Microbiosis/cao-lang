# Exact Win64 selected import symbol index
The expanded CWP7/8 profile from the previous stage removes the final import count and name-pool quotas, but selected record insertion, symbol resolution, archive short-import candidate matching and independent writer duplicate checks previously used repeated linear scans. This revision indexes rather than reorders selected imports. No frame, IAT, ILT, PE, ABI, CWB3 or workspace format changes; valid prior outputs remain byte-identical.

- The producer creates immutable exact-key entries in the original selected row space. A zero tag is the exact case-sensitive padded name; a nonzero tag is the ordinal plus exact normalized DLL. Heap sort and adjacent equality check have an input-order-independent O(n log n) bound and use actual-sized allocation. Binary searches are O(log n), including direct and __imp_ forms. A pre-archive index represents the explicit pins; a final index validates the whole selected set. Row IDs and selected order are unchanged. Geometrically retained input buffers keep keys valid while candidates append.
- Short-import archive selection probes the two exact spellings in each existing sorted object index and checks the equal-key range, preserving section-record and strong external semantics, explicit pins and rejection of duplicate demanded candidates. Unselected candidate records remain structurally validated. Ordinary static archive selection is unchanged apart from using the faster explicit import lookup.
- The independent CWP7/8 writer constructs and sorts exact logical keys from its own validated records, independently rejecting named and DLL/ordinal duplicates. Compact CWP4/5's at-most-six validation is unchanged. Actual frame/layout bounds and allocation failure still reject cleanly.

## Reproduce and evidence
`python3 -B verification/win64-import-index/verify.py --receipt result.json --prior <previous-win64-exe-dir>` compares actual native previous/current tools, the staged reader/writer and direct build. Linux harness tests use an explicitly enabled synthetic DLL mapping, including a second DLL for same-ordinal namespace validation; real seven named DLL imports and compact profiles are separately exercised. Windows native verification uses the real named imports only. Full G2 verifier includes this suite.

- 24 positive application cases, 11 negative classes. 16,385 live named/ordinal imports from explicit objects and a 2,736,635-byte packet with an actual ar archive, each producing 1,445,376-byte PE and running at preferred/alternate bases; old and new carrier/image bytes match. GNU objdump lists 16,387 import descriptors (including the two built-in SDK descriptors).
- 4,097 explicit/archived imports, 1,025 ordered, reversed and seeded-shuffled member orders; record bytes checked against independent input order. Prefix/case-sensitive symbols, 31-byte names, shared direct/IAT spellings, same ordinal in distinct normalized DLLs, explicit pins and unused duplicates accepted; demanded duplicates, missing and malformed records, independent duplicate keys, and three actual index allocation failures rejected.
- 257 archive imports sealed into the 43,886-byte CWB3 lock, fresh/reviewed/replay/caolib exact and actual exit 42; prior lock and PE byte-identical. No change to source-level application code.

## Same-input benchmark (12 runs each)
Native Cao process CPU-time medians, including harness startup; wall and RSS in performance.json. Previous and current outputs verified byte-identical.

| 4,097 selected imports | Previous CPU | Current CPU | ratio |
|---|---:|---:|---:|
| Explicit producer | 306.4815 ms | 13.946 ms | 21.98x |
| Archive producer | 557.9215 ms | 19.989 ms | 27.91x |
| Independent PE writer | 45.062 ms | 3.4925 ms | 12.90x |

Six-import producer 1.890 → 1.6185 ms (launch-dominated; no substantive speed-up claim). Harness process median peak RSS for large tests was 14,680 KiB in both cases. No universal speedup claim for arbitrary object or archive graphs. This is not a Windows OS or physical ARM/RISC-V benchmark. The fixed 31-byte short-import symbol/DLL record fields and independent COFF name-length restrictions remain; they require a separate protocol/name representation revision.
