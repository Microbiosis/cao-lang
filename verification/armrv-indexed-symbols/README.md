# ARM64 / RISC-V64 indexed symbol lookup

Retain original symbol records and order. Each object now prepares a
deterministic heap-sorted U32 export index (bounded O(n log n) even for
adversarial input order), and binary-searches names within that index.
The same machinery detects duplicate import/export names; the temporary
import sort index is then reused as a direct map from ELF symbol row to
normalized import slot. Local function/data/constant symbol IDs already
occur in ascending ELF row order, so these searches use binary lookup.

This does not reorder output, COMMON allocation, object selection or
weak precedence. Strong/weak/COMMON and kind conflicts, archive exclusion
of undefined weak symbols, and genuinely absent optional pointers keep
their original behavior. Existing size, relocation, lock and output
validation remains intact. There are still quadratic interval-overlap
checks and relocation pairing passes; this is not a claim of globally
logarithmic linking or unlimited objects.

The added index takes 4 persistent bytes and 4 temporary bytes per actual
ELF symbol row. The temporary index is freed after parsing. Clang static trio_main frames
change 6320→6448 bytes (ARM64), 6336→6448 bytes (RV64); tool sizes shrink
25272→25048 and 30496→30176 bytes respectively. See memory.json. Neither lock
format nor the ABI changes.

The [direct receipt](indexed.json) compares exact old/new CBL3 records and
ELF images for 27 real input profiles per target, including 1,024 call
symbols with deterministic scrambled equal-length names, 512 imports
and 1,024 paired RELA rows. 36 negative checks per target remain rejected.
Seven alternating identical large-input QEMU runs show median host process
CPU time ARM64 337.558 → 95.905 ms, RV64 427.725 → 246.426 ms.
This includes emulator cost, not physical-device timing; the result is
specific to the tested 1,024-name input. Small-case measurements are
recorded separately in small.json. No claim of faster arbitrary programs.

Run verify.py with the preceding release's exact target linkers,
matching QEMU-user and Clang for independent fixture creation.

The [dual reconstruction](dual-rebuild.json) performs all 140 source chunks
with the two matching native compiler generations and produces four exact
tools (also matching the official decoder). The unchanged SDK components
match the independently rebuilt generation receipts in sdk-reuse.json.
Broad acceptance includes 52 direct ARM/RV profiles, three legacy lock
suites, prior loaded pools, wide raw CBL3/CMR1/ELF and managed discovery
regressions, 1,962 numerical comparisons per target including both library
and provider upgrades with old-lock replay, 40 x86-64 workspace profiles
and 25 x86-64 linking profiles. No physical target or new Windows OS
execution is claimed.

[High-count managed acceptance](managed-acceptance.json): both targets build
128 imports and 256 raw RELA rows through native and caolib author/reviewed
paths, automatic discovery, upgrade 147→148→147, exact prior lock replay,
and rejection without output for an unused high import.
