# ARM64/RISC-V64 dynamically sized loaded pools

The native CBL3 trio linker no longer allocates three fixed 4 KiB buffers
for every possible piece or rejects code, read-only data, writable initialized
data and NOBITS/COMMON at that quota. It first sizes the aligned sections
with checked U32 image-relative fields; then maps only the actual merged
initialized code/data bytes, with zero-fill for gaps. NOBITS/COMMON contributes
only to memory extent, not a file-backed allocation. Classification and archive
scratch reparses release their previous mappings, including on failure.

Code, data and COMMON layout use 64-bit arithmetic before checking the existing
U32 relative-offset representation (independent of the CBL3 file payload length); the final file and memory layout must fit
as well. Each relocation still checks its original function/data extent,
actual resolved symbol bounds, source slot, alignment, permissions and target
instruction width/range. For an unresolved symbol, authoring now verifies
that the addend fits its representation; the final extent is necessarily
checked when the definition is resolved. A malformed negative or overflowing
addend still fails at authoring. The existing normalized high/low relocation
record stores a U16 distance: a gap above 65,535 bytes is explicitly refused
rather than wrapped. The 16 selected-piece, 14 member and historical 48 per-category
symbol/relocation counts, 64 parsed archive members, 256 section count,
fixed ABI and ELF input constraints remain independent. CPL1/CBL1/CBL2
older profiles are not widened in this change.

The independent fixture branches across actual executable padding into a
named far function and loads, stores and reads the last aligned cell in each
RO/RW/BSS object. Direct and cross-object variants use actual pools of 4,095,
4,096, 4,097, 8,193, 131,073 and 1,048,577 bytes, and up to 1,048,576 bytes of loaded code
padding (the largest RV64 fixture uses a wide CALL/PLT tail pair instead of short JAL); the actual output is 86 for 9+10. The exact linked image is identical
for local and cross-object forms. BSS remains absent from the file-backed
segment. Invalid local/cross-object extents, declared sizes and combined
U32 image overflow, branch reach and U16 pair truncation refuse output.
Separate COMMON regression includes an 8,193-byte coalesced extent.

```sh
python3 -B verification/armrv-dynamic-pools/verify.py QEMU_BIN_DIR --clang CLANG --receipt /tmp/dynamic-pools.json
python3 -B verification/armrv-dynamic-pools/verify-managed.py QEMU_BIN_DIR --clang CLANG --receipt /tmp/managed.json
```

[Static-stack measurement](memory.json), measured with Clang 19 at -Oz
using -fstack-usage: ARM64 trio_main 391,888 to 183,408 bytes;
RISC-V64 392,080 to 183,584 bytes. The actual initialized pool mappings
are separately sized from the inputs, so these are static-frame reductions,
not total process RSS measurements. [Same-input authorization](same-input.json)
compares exact record bytes; noisy host QEMU wall samples do not establish
a speedup. The compiler, ABI and unchanged SDK components retain prior exact
source-rebuilt evidence; new native linker products require both target
generations to reconstruct the committed Cao encodings.

[Managed regression receipt](managed-regression.json): both targets execute 8,193-byte data pools and a far branch over 8,192 bytes through native and caolib author/reviewed, automatic cross-object discovery with exact CMS1 source ledger, upgrade 86→87→86 with old-lock replay, and failure on a smaller resolved extent without publishing. The 52 ARM/RV direct profiles, three legacy lock suites, prior wide CBL3/CMR1/object native and manager regressions, 1,962 linalg comparisons each (including version and provider upgrades/old locks), 40 x86-64 workspace profiles, 25 x86-64 link profiles all passed. [Reconstruction receipt](dual-rebuild.json): all 140 actual target-compiler source chunks, four products and exact official decoder matches. [SDK reuse](sdk-reuse.json) records independently verified unchanged tools; no new physical hardware or Windows OS run is claimed.
