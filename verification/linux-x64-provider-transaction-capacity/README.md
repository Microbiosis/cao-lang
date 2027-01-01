# Native x86-64 provider transaction capacity

The official raw/native-bound path no longer imposes the old fixed 1 MiB
object and provider payload/receipt budgets. Front-data streams the verified
regular-file byte extent, including EOF; object framing snapshots its
actual bytes; CSM/CSE/CRP/CPO native subprocesses spill input to an anonymous
file and map the actual stream size. The dispatcher independently snapshots
raw ELF, bounded ABI metadata and symbol receipts, hashes the exact raw and
ABI snapshots, then allocates its child frame by the actual data, symbol,
relocation and section counts. Compose and relocation ownership use actual
payload extents; the relocation private row holds a full u32 patch offset
and validates signed rel32 results. Query-plan reads CPR1, binding and machine
bytes separately and uses dynamic allocation, while final image creation
checks the actual combined U32 layout (including app and metadata). No
external tool is required by the SDK; GNU assembler is only a fixture generator.

At this milestone the legacy ELF-header, symbol-name and RELA preflight receipts still had
independent u24 fields (respectively table offset, name offset and raw
relocation place). These u24 limits were subsequently removed by the [wide-field upgrade](../linux-x64-provider-wide-fields/README.md). A standalone raw object previously had to satisfy those field profiles;
the synthetic merged object relocates all input references before the
provider transaction, with its raw section table at offset 64 and no RELA
rows. Thus it can carry real loaded >16 MiB data with no artificial 1 MiB
limit. Remaining U32 frame and image representability limits, section and
symbol counts, ABI and relative relocation widths, and physical resources
remain bounded. The ordinary compiler installation seed slot is separate.

The focused verify.py test uses a real raw ELF with a high PC32/PLT32 patch,
fresh exact object lock, and actual application output; it also rejects
a stale-byte mutation, truncation, invalid relocation, output collision and
a sparse unrepresentable 4 GiB object before reading it. The formal
two/three/four/many paths, managed declared sources, archive selection,
dynamic imports, writable/BSS and COMMON are separately exercised by the
full linker/workspace gates. Runtime seed changed; rebuild and update the
set of tools and its image-seed lock together. No language or public ABI
format change.
