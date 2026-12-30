# ARM64 / RISC-V64: dynamic selected-object layout

The native trio uses a geometrically extended mmap/mremap vector for selected
ELF descriptors and an independently allocated final code/data offset table.
The previous 16-piece limit applied even to a valid explicit CMR1 packet or
to a required chain extracted from archives. Allocation now follows actual
selected objects, with a conservative protocol-derived bound (U32 provider
payload / minimum 68-byte member extent plus app and stdlib). All raw record
lengths and exact hashes, section alignment, U32 image offsets, symbol and
relocation validation, and the fixed three ABI entries remain enforced.
Descriptors point to independently mapped text, data, scratch or table
arenas; vector movement cannot invalidate those pointers. Selection consumes
the same earliest candidate in the same order; growth occurs only after it
has been selected, and no descriptor remains live across growth. The final
offset table is allocated only once selection is complete.

The prior workspace discovery and CMS1 production still had the 16 independent-role
limit; the [role-vector generation](../armrv-workspace-role-vector/README.md) removes it. The explicit three-role source entry accepts one provider source
emitting a larger CMR1. That is not automatic discovery of more packages.
No new ABI or wire format; old valid CBL3 locks retain exact bytes and output.

## Acceptance

[Selected chain and formal build receipt](selected.json): 5, 16, 17, 33, 65,
66 and 129 selected objects on both instruction sets. Every function is called,
with identical images for explicit members and reverse-ordered BSD archive
members; the exact preceding linker rejects above 16. The 129-object program
returns 148 for 9+10. Missing and duplicate definitions, forged count,
truncation, trailing bytes and altered object hashes fail closed.

[Mixed data receipt](selected-data.json): 69 selected code/RO/RW/BSS objects,
including 31 independent extra pairs of data-only members. A separate PT_LOAD
inspection follows 32 distinct initialized PREL32 pointer destinations to the
value 11; the actual application reads the final original data and returns
89 for 9+10. Missing and duplicate data objects fail closed.

The 17-object explicit CMR1 was actually emitted by the third Cao source in a
three-role workspace: ARM64 source 123,555 bytes / CMR1 8,604 bytes, RV64
169,186 / 10,956 bytes. Native fresh/reviewed replay and caolib author/reviewed
all produce the same locked bytes, same executable and result 36 for 9+10.
Source tampering refuses output.

Five interleaved pairs at the old 16-object boundary: median QEMU host CPU
ARM64 14.098→11.714 ms, RISC-V64 10.763→9.258 ms; median RSS unchanged at
19,428 and 18,304 KiB respectively. These are short shared-host workloads,
not a general speed guarantee. Native linker binaries shrink by 32 and
512 bytes, respectively. All execution is matching QEMU-user, not physical
hardware; unchanged Win64 evidence is Linux ABI rather than Windows OS.

## Regression and reconstruction

Both matching target Cao compiler generations compiled and executed
[140 actual source chunks](dual-rebuild.json) (ARM64 32 each, RV64 38 each);
the concatenated outputs, independent development reference and official
decoder are byte-identical to their distributed linker.

[52 direct profiles](direct-regression.json), [historical locks](legacy.json),
[wide CBL3](wide-cbl3.json), [CMR1](wide-cmr1.json),
[objects](wide-object.json), [dynamic tables/pools](pools.json),
[symbols](indexed-symbols.json), [relocations](reloc-index.json),
[intervals](interval-index.json), [archive index and managed replay](archive-index.json),
[archive demand](demand.json), [managed demand](demand-managed.json),
[container regression](containers-managed.json),
[wide-object managed](wide-object-managed.json),
[pool managed](pools-managed.json), [native package execution](native-package.log),
[ARM64 linalg](arm64-linalg.json) and [RV64 linalg](riscv64-linalg.json)
(1,962 comparisons per target), [40 x64 workspace profiles](x64-workspace.json)
and [25 x64 linker profiles](x64-link.json) passed.
[Exact unchanged SDK verification](sdk-reuse.json) checks four compiler
generation pairs, 36 unchanged ARM/RV target products, 85+24 x64 products
and 12 Win64 products against the prior actual dual-generation receipts.
