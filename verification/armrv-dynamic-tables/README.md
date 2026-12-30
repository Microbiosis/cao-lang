# ARM64 / RISC-V64 dynamic symbol and relocation tables

The restricted native static linker no longer fixes the number of named
imports, exports or each normalized fixup category at 48, aggregate exports
at 96, raw relocation rows at 96, or import coverage to a 64-bit mask.
It validates each nonempty ELF RELA section against its original section
and symbol table, checks row totals and maximum section size, and allocates
persistent records and parse scratch from those actual counts. Scratch is
released after parsing, including error paths; import coverage is recorded
per symbol row. This changes no ABI or lock format.

The existing selected-object count (16), CMR1 members (14), archive member
count (64), section count (256), paired relocation distance (U16), layout
(U32), exact lock and instruction checks remain. Name lookup was linear per relocation in this release; the subsequent
[indexed-symbol change](../armrv-indexed-symbols/README.md) replaces that search.
This is not a general-purpose ELF linker.

Direct acceptance: 26 positive profiles per target including 512 distinct
named calls, 512 imported data pointers, 1,024 raw paired RELA rows and
513 application ABI calls. Previous 48-row output is byte-identical;
the prior linker rejects the 49th case. High unused/missing/duplicate
symbols, invalid relocation records and stale locks reject output.
See tables.json for individual cases and hashes.

Clang 19 static trio_main frame size: ARM64 183408 -> 6320 bytes,
RV64 183584 -> 6336 bytes. Dynamic heap allocations depend on actual
row counts; these figures describe static stack frames, not peak RSS.

The identical small CBL3 input produces the same executable bytes in both
versions. Seven alternating host QEMU-user observations in the follow-up
run had median wall times 10.443 → 11.755 ms (ARM64) and 8.228 → 9.122 ms
(RV64), including emulator overhead and background jobs; no speedup is
claimed. [Memory accounting](memory.json), [initial timing](same-input.json)
and [follow-up timing](same-input-followup.json) distinguish static frame,
requested dynamic bytes and host RSS.

[Target reconstruction](dual-rebuild.json): all 142 source chunks rebuilt
by the exact two matching native compiler generations, four products,
exact installed binaries and official decoder output. The unchanged SDK
products were independently matched against prior generation receipts
([SDK reuse](sdk-reuse.json)). Regression checks include 52 ARM/RV direct
profiles, three legacy lock suites, dynamic pools, wide CBL3/CMR1/object
profiles, both targets' managed wide-object and pool paths, 1,962 linear
algebra comparisons per target (including upgrades and old locks), and
40 x86-64 workspace + 25 x86-64 link profiles. No physical-device or new
Windows OS execution is claimed.

[Managed acceptance](managed-acceptance.json): both targets build a real third-party provider using 128 imports and 256 raw RELA rows via native and caolib authored/reviewed paths. Automatic source discovery, exact CBL3, new version result 148, prior lock replays 147 byte-for-byte, and an unused high import rejects without publishing.

Run verify.py, verify-managed.py and measure.py with matching QEMU-user and
native SDK; see their command-line help.
