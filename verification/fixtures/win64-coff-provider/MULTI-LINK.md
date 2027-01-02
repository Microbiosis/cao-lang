# Native multi-object AMD64 COFF linking

`cao-coff-multi-link.exe` reads a binary CMX1 packet on stdin:
four bytes CMX1, little-endian u32 object count (at least 2), then a
little-endian u32 byte length and exact COFF bytes for each object.
The aggregate input is bounded by the u32 packet representation and actual allocation/IO resources, not a fixed 1 MiB buffer. There is no trailing data.
The native tool validates each object and resolves named definitions and
references across the entire group, lays out code then read-only data with
section alignment up to 64 bytes, applies REL32 through REL32_5 and the bounded initialized-data ADDR64/ADDR32/ADDR32NB family, and
writes CWP1 (RX-only) or CWP2 (RX plus RW/BSS) only after successful linking. The existing
`cao-coff-pe-link.exe` consumes either image and emits an executable with
the standard scalar-pair provider-call entry. The entry is the unique
external function `cao_pfn`; other object names and ordering are unrestricted.
The CWP1/CWP2 provider starts at a fixed 128-byte offset from the RX start in the aligned PE
emitter; all offsets are relative to that provider base.

This bounded native linker also enters the existing CWB3 locked workspace
through a CMX1 provider packet; the object digest covers the full packet,
including every constituent byte and order. It supports up to 16 nonempty input sections per object using .text, .rdata, .data and .bss base names or grouped contributions, canonical contiguous
raw data followed by relocation tables, then symbol/string tables,
symbol rows and their string table bounded by the actual COFF file,
u32 frame and allocation resources (no fixed 256-row or 16 KiB quota);
ordinary U16 or extended COFF relocation count per section, checked against its actual file table and nonoverlapping relocation spans. CMX1/2 images are dynamically allocated from the checked PE32+ layout, with no separate 64 KiB image quota, including CWP3–6 feature profiles. ASLR and unwind account for the additional virtual page; independent import, relocation-site and unwind-row metadata limits remain. Ordinary COFF overflow flag and the leading count record are validated as described in [extended relocation acceptance](../../win64-extended-relocations/README.md). The sentinel is included in the occupied file span and excluded from actual relocation application. The original COFF
row indices remain stable and a separately sorted exact name index checks
duplicates and resolves lookup in logarithmic time per object.
Static and strong external symbols (short or canonical 9–63 character
long names), ordinary section definition auxiliary rows, forward/backward
references and cross-object RO data references are accepted. Every
undefined external row must resolve even when unused. Every duplicate
strong definition fails; relocation addends must remain within the
defining section. Invalid frames emit no bytes. It does not implement
arbitrary COFF layouts, weak definition selection beyond the explicit alias profile below, general COMDAT,
relocations outside the supported types/sections, archives, DLL imports, Windows unwind metadata,
or arbitrary library ABI authoring. Those are distinct remaining tasks.
The native workspace uses the existing fixed scalar-pair ABI; the composite
lock hashes the whole input packet, not individual package provenance.
The managed entry below also pins each selected object through its package manifest.

`verify-multi-link.py` exercises the two native tools and the emitted
application, all six permutations of three independently formed COFF
objects, four/eight-object graphs, replacement data, writable globals and BSS across
separate objects, fresh/reviewed/replay and 28→29 upgrade, malformed packets,
and native G1/G2 reconstruction with empty PATH. On Linux it uses the
explicit Win64 ABI fixture harness, not the Windows OS. On Windows it
runs the PE tools directly. The optional assembly/C reference is only for
development; the distributed linker is reconstructed from its canonical
Cao source by the native SDK rebuilder.

## Native Windows OS acceptance

On 2026-12-23, the bounded 12-product SDK was independently rebuilt over two
generations in native Windows AMD64 with empty PATH; the real PE loader ran
the locked application, writable and multi-object workspace checks. The
[OS receipt](../../windows-x64-coff-acceptance-20261223.json) records exact tool
hashes, OS and flags. This does not establish arbitrary COFF/DLL support or
complete caolib self-hosting.

## Native managed object packages (Windows profile)

No manually assembled CMX1 input is needed with the explicit native entry:

```text
cao-workspace-build.exe --fresh-managed REGISTRY WORKSPACE ABI NEW_DEPS_LOCK NEW_CWB3 NEW_EXE
cao-workspace-build.exe --reviewed-managed REGISTRY WORKSPACE ABI DEPS_LOCK CWB3 NEW_EXE
cao-workspace-build.exe --replay CWB3 NEW_EXE
```

A Windows-profile package declares each prebuilt independent AMD64 COFF file
in its `cao.package` with the tab-separated row
`file  object  ENTRY  SHA256` (actual delimiters are tabs); the exact bytes
are in `objects/ENTRY.obj`. Alternatively, declare
`file object-source ENTRY SHA256` for a canonical Cao byte emitter in
`objects/ENTRY.cao`. This uses the same seven byte-emitter operations as
the native SDK rebuilder (±1, ±10, ±16, emit) with optional ASCII whitespace
between complete instructions. The checked source is decoded in process,
not launched as an arbitrary program, and emitted COFF is pinned in CWB3.
Mixed source/prebuilt entries are supported; duplicate same-package entry
names across the two kinds are refused. Existing app fragments remain `fragment`.
The native resolver selects the root and transitive dependency versions,
checks each manifest, gathers object entries only from selected packages,
and orders them lexically by package and entry. It rechecks manifest and
object bytes as it copies them into CMX1. Both dependency and combined
object locks must match in reviewed builds; frozen CWB3 replay does not
consult the current registry. For format 2, every selected object requires
an allowed `effect	object	ENTRY	MASK` declaration in cao.deps; this
checks declared policy, not the actual effects of arbitrary machine code.
No external linker, packer, or compiler is called in these build paths.

This is a Windows native resolver profile for existing COFF binaries and
canonical Cao byte-emitter sources; it does not compile arbitrary provider source, install binary packages via
the Zig manager, or imply that Linux package readers accept this extension.
The fixed scalar-pair ABI and actual frame/image bounds still apply; the historical 1 MiB aggregate input limit has been removed. Four/eight independent objects, transitive package selection,
version upgrade 28→29, old-lock reproduction, and malformed/damaged input
refusals are tested with the Linux Win64 ABI fixture. The older Windows OS
receipt does not cover these changed executables; repeat a real OS
acceptance to verify them on Windows.

The complete Windows COFF SDK (compiler plus eleven tools) was rebuilt twice
under empty PATH in the Linux Win64 ABI fixture, byte-identically. G2 passed
the existing regression suite and the new managed-object path. The
[stage receipt](../../windows-x64-managed-abi-acceptance.json) records
scope and hashes. This is still not a Windows OS receipt.

Source-only four-object and mixed eight-object runs match the prebuilt PE
and CWB3 byte for byte, with results 28 and 29, old-lock reproduction and
eight additional refusals (changed/missing source, malformed/dangling
instruction, wrong target, disallowed/missing effect, duplicate entry).
These checks use the Linux Win64 ABI fixture, not a new Windows OS run.

## Fixed-base initialized-data absolute relocations

CMX1 accepts the AMD64 COFF ADDR64, ADDR32 and ADDR32NB (RVA) kinds in
aligned initialized .rdata/.data slots. Target+signed addend must remain
within the defining section; typed function entry addresses require zero
addend. Mixed-width overlap, invalid alignment, missing/duplicate symbols,
wrong type and stale locks fail. Absolute addresses are written relative to
the fixed PE image base 0x400000 and the provider prefix RVA 0x2080.
The PE does not have a base relocation directory or ASLR; no change is made
to the single raw COFF profile, DLL imports or COMDAT.

The six-object fixture executes an indirect function call, writable and
zero-initialized data through absolute pointers, and a RO value using a
base-relative RVA. The split-stage and direct PE agree; source-only package
authoring, mixed source/raw upgrades 41 to 42, and old CWB3 replay 41 pass.
The full native compiler and eleven-tool double reconstruction is tested
through the Linux Win64 ABI harness (not Windows OS). See
[acceptance](../../windows-x64-coff-absolute-abi-acceptance.json).
The optional developer-only generator is `build-multi-reference.py`.

## Explicit weak external aliases

CMX1 accepts IMAGE_SYM_CLASS_WEAK_EXTERNAL (105) with one canonical auxiliary row: TagIndex identifies a defined primary symbol in the same object, Characteristics is IMAGE_WEAK_EXTERN_SEARCH_ALIAS (3), and remaining bytes are zero. A unique compatible strong external overrides the alias, regardless of input order. Without a strong definition the declared local fallback is used. The bounded profile rejects undefined/auxiliary/weak fallback targets, incompatible typed functions, ambiguous repeated unresolved weak aliases from distinct objects, duplicate strong definitions and all other search policies. Weak aliases do not trigger automatic archive extraction; chained aliases remain outside this profile. Both REL32 calls and initialized ADDR64 data pointers execute; changing only an independently versioned Cao emitter package switches the weak function to its strong override (26 to 32, old lock 26). Eleven malformed packets are rejected at all three public link entry points. See the full double-generation [Linux Win64 ABI receipt](../../windows-x64-coff-weak-alias-abi-acceptance.json); this is not Windows OS acceptance.

## Grouped COFF sections

The historical bounded CMX1 profile accepted 1–16 section headers per object (nonempty contributions become image bytes), including the four base section names and a nonempty $ suffix composed of letters, digits, underscores and dots. Short names are inline, long section names (9–63 bytes) use canonical decimal /offset into the COFF string table; auxiliary symbol rows use ordinary 0/offset and must match the referenced section. Input section flags must match the base. Across objects, layout is stable by base kind and full section name, with equal names in input order. Section-local bounds remain independent. The fixture executes cross-section and cross-object calls/data, inspects RO/RW contribution order (including equal-name stability), accepts 16 and rejects 17 sections, and rebuilds source-only managed packages 40 to 41, old lock 40. Nine malformed inputs are rejected at all three public link entries. Full double-generation [Linux Win64 ABI receipt](../../windows-x64-coff-grouped-sections-abi-acceptance.json) is not Windows OS testing. General COMDAT selection and arbitrary custom section classes were then out of scope. The fixed section-count quota has since been removed; see the current section capacity acceptance.

## Non-associative COMDAT selection

CMX1 accepts IMAGE_SCN_LNK_COMDAT contributions with a matching section-definition auxiliary row and a unique external key at section offset zero. Other symbols must be local. NODUPLICATES (1) refuses repeated keys; ANY (2) picks the first object/section contribution; SAME_SIZE (3) requires equal length; EXACT_MATCH (4) requires equal content and length and is restricted to relocation-free contributions. The selection, base kind, full section name, alignment and key type must match across candidates. Discarded groups do not enter layout; references by kept sections to their discarded external key are redirected to the selected key. References to discarded local symbols fail. Discarded relocations are still structurally and range checked. Ordinary strong-definition conflicts remain errors. The fixture executes function and data selections, retained references and an initialized data pointer, tests source packages 26 to 27 with old-lock 26, and rejects fourteen invalid packets at all three link entries. The [double-generation Linux Win64 ABI receipt](../../windows-x64-coff-comdat-abi-acceptance.json) is not Windows OS testing. This non-associative stage did not cover associative COMDAT, EXACT_MATCH with relocations, LARGEST/NEWEST or DLL imports.

## Associative COMDAT (5)

Within the supported section classes, the auxiliary section number identifies a same-object COMDAT parent. A bounded traversal resolves the non-associative root independent of the section and symbol row order; missing/zero/out-of-range/self/cyclic/non-COMDAT parent graphs fail. Association descendants are not selected independently: the root contribution controls whether the entire group stays in the image. The fixture uses code with a RO absolute pointer to RW data two associations deep, checks the losing data is absent, tests retained references to the discarded associated external (rebound to its live definition), local surviving pointers and unused losing globals. Kept references to a discarded local or to a discarded global without a live counterpart fail. Source packages 26 to 27 and exact old-lock 26 are executed; eight malformed packets are rejected through all three entries. See [full dual-generation Linux Win64 ABI receipt](../../windows-x64-coff-associative-abi-acceptance.json); this is not Windows OS. That stage did not cover general custom section classes, Windows unwind registration, EXACT_MATCH with relocations, LARGEST/NEWEST or DLL support.

## Relocation-aware EXACT_MATCH and LARGEST

EXACT_MATCH (4) compares raw content (including addends), relocation count/sites/types and semantic targets, independently of object-local row indices. Global symbols must have matching names and types; static targets must belong to their own contribution and have equal offsets and types. Weak external and cross-contribution static targets are outside this profile and rejected. The LARGEST (6) strategy selects the largest matching contribution, stable first for equal length; when the winner changes the associative descendants follow their own root. Actual code reads global and local data in matching relocated sections, reordered symbol rows produce identical carrier, both orders choose the largest cohort, and the independent locked source packages change 32 to 27 while old lock stays 32. Raw objects and emitted source lock/image agree. Six invalid packets through three entries (18 refusals), tampered lock and existing regressions are checked. Full [dual-generation Linux Win64 ABI receipt](../../windows-x64-coff-exact-largest-abi-acceptance.json), not Windows OS. That stage did not cover NEWEST, arbitrary COFF section types, broader static-target equivalence, DLL or ASLR.

## NEWEST and output-section-relative relocations

NEWEST (7) selects the contribution with greatest unsigned COFF timestamp, stable first on tie, including zero; the timestamp is part of the locked bytes, with no wall-clock dependence. Associated contributions follow the resulting selected root. SECTION (10) writes a two-byte final PE section index: merged RX is 2, optional RW/BSS is 3. The addend must be zero. SECREL (11) writes a four-byte offset from the final output section start: RX includes the 128-byte provider prefix; RW is relative to the separately aligned writable image. Both require naturally aligned initialized RO/RW slots, with existing section-local target and overlap checks. Tests independently inspect PE headers and actual file offsets, ensure neighboring 16-bit data is preserved, and execute code reading the indices and offsets. Managed source packages switch newest groups 32 to 27 and section-relative metadata 37 to 33; old and frozen locks reproduce both originals, tampered locks fail. Eight malformed packets at three public entries (24 refusals). [Full dual-generation Linux Win64 ABI receipt](../../windows-x64-coff-newest-secrel-abi-acceptance.json), not Windows OS. Selection values 1–7 are bounded by the profiles above; no generic PE section classes, dynamic imports, ASLR, TLS or unwind metadata emission.

## Code address immediates, ABS scalars and decorated identifiers

The CMX1 provider accepts ADDR64 on the eight-byte immediate in canonical
REX.W MOV r64,imm64 (48/49 B8–BF), and ADDR32/ADDR32NB on the four-byte
immediate in MOV r32,imm32 (B8–BF, optional 41 prefix). Relocation field
bounds and preceding opcode overlap are checked; this is not a general
x86 instruction decoder. Local and global IMAGE_SYM_ABSOLUTE (-1, type 0)
symbols use their scalar u32 value rather than an image base, with bounded
signed addend and unsigned result check for ADDR32. ADDR64/ADDR32 accept
these in the same data and immediate slots; RVA, PC-relative and section
relocations to scalar constants are refused. Weak ABS fallback and local
ABS in EXACT_MATCH are not supported. Short/long symbol names may contain
the additional ASCII punctuation ? @ $ . and match case-sensitively;
this does not implement C++ ABI or DLL imports.

A five-object fixture uses MOV absolute function/data addresses, RVA,
local and external absolute scalar constants, and a decorated function
name. Direct/split builds execute 77 and 79, independent native source
packages upgrade 54→56 with old-lock 54, and raw/managed output matches.
Eleven malformed packets are rejected at all three link entries (33
refusals); tampered lock is refused. Complete 12-product G1/G2 rebuild
and existing regressions passed in the Linux Win64 ABI fixture. See
[acceptance](../../windows-x64-coff-immediate-absolute-abi-acceptance.json).
The image remains fixed-base; no Windows OS re-test, ASLR or arbitrary
COFF support.

## Opt-in CMX2 / CWP3 relocatable PE profile

The fixed CMX1 and CWP1/CWP2 formats are unchanged. CMX2 has the same ordered object lengths as CMX1, but explicitly requires all base-dependent image references to be represented by COFF ADDR64; any retained base-dependent ADDR32 is rejected. A nonzero, actual-sized, sorted list of image RVAs for ADDR64 claims follows CWP3's RX/RW bytes. Header is the CWP2 24-byte layout with magic CWP3 and claim count in the former reserved word. Scalar ABS and ADDR32NB/RVA do not contribute. The direct linker, split carrier/writer, author and workspace driver share the linker. The writer checks sorted disjoint initialized slots and actual image target ranges, constructs page blocks of DIR64 entries with ABSOLUTE padding, expands headers to 0x400, moves raw import/text bytes without changing their RVAs, makes the built-in exit call RIP-relative, clears RELOCS_STRIPPED, and sets DYNAMIC_BASE/HIGH_ENTROPY_VA. The output uses a separate read-only discardable .reloc section. It cannot discover arbitrary embedded preferred-base literals and opt-in input must obey this object contract. It is not a DLL, TLS, arbitrary PE relocation, or custom Windows loader implementation.

For the native managed entry specify image<TAB>aslr immediately after CAO-WORKSPACE 1 header (or after the allow row in format 2), before require/use. The workspace hash pins the mode. With --fresh-managed / --reviewed-managed the resolver automatically composes CMX2 from the locked object or object-source declarations. For explicit provider bundles use CMX2 and the existing --fresh / CWA1 paths without this managed workspace directive.

verify-aslr.py tests actual Win64 function/data/BSS accesses, DIR64 code and RO/RW slots, scalar/RVA exclusion, malformed carriers and source package upgrade/old lock. On Linux a restricted fixture loader honors emitted base relocation blocks at the preferred address and two independent addresses above 4 GiB. This is Linux Win64 ABI evidence, not native Windows loader or ASLR verification. The fixture also runs on native Windows when available. See [incremental acceptance](../../windows-x64-coff-dir64-aslr-abi-acceptance.json).


## Named DLL imports (CMX1 / CWP4, fixed base)

The native linker accepts the standard AMD64 short import object (0/0xffff signature, version 0, machine 0x8664), initially code imports with NAME type only. The exact data is the NUL-terminated function name and DLL basename, no extra bytes. Names are bounded ASCII identifiers; DLL names are normalized to lowercase and must end in .dll, without directory paths. Up to three distinct imported names (two or more conventional COFF objects, eight total records); the generated strings must fit in the reserved 176-byte .idata tail. A matched undefined external is the conventional __imp_NAME, type 0. Zero addend IMAGE_REL_AMD64_REL32 references from canonical RIP-relative indirect CALL/JMP or MOV r64 are supported; references across objects share the same IAT slot. Duplicate, conflicting global strong definitions, missing and unused import declarations, were rejected, along with data/ordinal imports and ASLR with imports in the initial profile. The extensions below cover these cases.

CWP4 extends the 24-byte carrier header: the final word is 16 times the number of imports (number of DWORDs of metadata), followed by RX and initialized RW bytes and 64-byte import entries (32-byte zero-padded symbol, 32-byte zero-padded DLL). The independent output writer validates the record count, strings, uniqueness and reserved .idata capacity. Original SDK imports and RVAs are unchanged. For one–three added imports, additional descriptors start at RVA 0x1028, with terminated import lookup tables at 0x11a0 and IAT at 0x1120, one 16-byte pair per import. Hint/name and DLL strings occupy 0x1350–0x13ff. The output import and IAT directory sizes reflect the added records. The host OS loads the actual DLLs; this is not a standalone dynamic loader, and the object lock does not pin external DLL contents. At that initial stage CMX2/CWP3 ASLR was separate (see the combined profile below). Ordinary existing CWP1/2/3 behavior is unchanged.

The locked workspace manager accepts short import objects via existing file object and file object-source entries, preserving exact package and CWB3 object lock; no external import linker/library or build-time DLL lookup. verify-imports.py covers one/two/three imports, two DLLs, MOV and CALL plus tail JMP, shared IAT slot across objects, direct/split equality, locked application, source/mixed package upgrade 42 to 43 and old-lock 42. Forty invalid cases refused. Linux fixture loader only interprets the actual PE tables and maps three known Win64-ABI test stubs; it does not load Microsoft DLLs. Native Windows verifier can execute actual system imports when run on the OS. [Dual-generation ABI acceptance](../../windows-x64-coff-named-import-abi-acceptance.json), not Windows OS. This initial receipt predates the extensions below.


## Named import thunks and combined DIR64 (CMX2 / CWP5)

A standard short-import record also resolves the matching undefined external function name (COFF type 0x20). A single 16-byte-aligned, six-byte RIP-relative JMP [IAT] thunk is allocated in RX per such name; zero-addend direct REL32 CALL/JMP and ADDR64 references in the existing canonical code or aligned initialized data slots may target it. Ordinary __imp_NAME references still resolve to the same IAT entry. Defined globals colliding with imported names, invalid direct relocation opcode/type/addend, and direct ADDR32/RVA are rejected. No thunk is introduced for pure IAT inputs, preserving that existing layout.

CMX2 now accepts the same short-import objects with its opt-in ASLR requirement. CWP5 uses the extended 24-byte header: final DWORD count equals 2 + number of DIR64 claims + 16 times number of import records; tail is DIR64 count, import count, sorted DIR64 RVAs, then 64-byte zero-padded import records. Writer independently validates both counts (nonzero DIR64 limited by actual initialized slots and frame/layout, 1–6 imports), addresses, metadata, and the two tables. The .idata raw file offset moves from 0x200 to 0x400 with CMX2's expanded headers, but import RVAs and thunks do not change. The .reloc section and DYNAMIC_BASE flags then work with the original/new import descriptors. At least one real DIR64 remains required. Existing CWP1–4 formats remain valid; fixed CWP4 also supports direct thunks. The native managed workspace uses its existing image/aslr directive, no host assembler/import linker or compatibility delegate.

verify-import-aslr.py exercises direct and IAT calls to one shared import, direct tail jump, equal thunk pointers in RO/RW with DIR64, direct/split parity and locked source packages 42 to 43 with exact old-lock 42, and 28 refusals. On Linux the actual PE import/relocation tables are interpreted by the restricted Win64 ABI fixture, at three distinct load bases (preferred plus two above 4 GiB); this is not native Windows OS or actual Microsoft DLL loading. [Full dual-generation acceptance](../../windows-x64-coff-import-aslr-abi-acceptance.json), with previous CWP1–4 regression. Data and ordinal imports are covered by the extensions below; import archive support is described below; TLS, unwind and DLL generation remain outside this profile.

## Named data import records

AMD64 short import typeinfo 5 (IMPORT_DATA, IMPORT_NAME) joins the existing typeinfo 4 route. The linker distinguishes data from code and accepts only the canonical RIP-relative MOV of the IAT pointer for data; it rejects direct name thunks and direct CALL/JMP through the data slot. The PE writer still needs only the same name and DLL fields because Windows resolves both to addresses. No DLL type lookup or runtime content pinning is implied. `verify-imports.py` writes and reads a shared data address from distinct objects, calls a named function, runs fixed and opt-in DIR64 images, and exercises managed source packages (42 → 43, old lock 42) and thirteen additional refusals. In Linux the fixture maps the actual PE entry for _fmode to local storage, not the real Microsoft data export; the three tested bases are Linux ABI only. [Full dual-generation acceptance](../../windows-x64-coff-data-import-abi-acceptance.json).


## Ordinal imports (CMX1/2, CWP4/5)

The short import header accepts typeinfo 0 (IMPORT_CODE, IMPORT_ORDINAL) or 1 (IMPORT_DATA, IMPORT_ORDINAL), with ordinal 1–65535 at offset 16. The first string is the local linker symbol; it may differ from the export name. The second is the DLL basename. Ordinary name imports retain their existing carrier records. An ordinal carrier record uses byte 0 = FF, bytes 1–2 = little-endian ordinal, bytes 3–31 = zero, followed by the same canonical DLL field. The independent PE writer emits the actual PE32+ ordinal flag (bit 63) and 16-bit ordinal in both lookup and IAT entries. No hint/name string is required. Duplicate DLL/ordinal pairs, unused imports, zero ordinal and malformed carrier records are rejected. Data keeps the IAT pointer-load restriction; code can use direct thunks, indirect calls and tail jumps. Up to six imports in total, including mixed names and ordinals (extended directory below).

The native managed workspace locks the exact short import object; DLL contents and ordinal assignment are the platform's runtime contract. The Linux harness uses synthetic fixture ordinals, not Microsoft DLL exports. On actual Windows the test obtains the selected system DLL's ordinal from its export table. The acceptance gate tests mixed named/ordinal imports across DLLs, local alias direct thunk, data with DIR64, package upgrade/replay and 19 negative cases. [Dual-generation receipt](../../windows-x64-coff-ordinal-import-abi-acceptance.json) is Linux Win64 ABI only.

## Import-library archive selection

CMX1/CMX2 accept an entire conventional AMD64 import library as one length-prefixed input. The archive parser bounds input and member counts, reads short-import records directly, supports standard two linker-member indexes and GNU/MS long-name references, and recognizes inert conventional .idata descriptor/null-thunk COFF records. Index payloads are not trusted as symbol authority. The native writer produces its own PE descriptors; ordinary static COFF members use the recursive selection profile below.

Explicit object definitions and explicitly supplied short imports take priority. The linker selects only short imports demanded by unresolved global symbols, in archive/member order; unresolved or ambiguous requested definitions fail. It supports up to six selected imports in total and eight inputs/selected objects under the existing limits. Unused archive members consume no IAT slots, and name/ordinal/data/direct-thunk/DIR64 semantics remain the same.

The managed package uses the existing object or object-source entries (magic distinguishes a complete archive from a COFF object). The complete emitted archive bytes enter the CWB3 object lock, including unselected members. Changing an unused member changes the lock without changing the executable. A package can ship an archive under its managed object entry or generate it from Cao source; raw CMX accepts a .lib file's original bytes. No external archive selector is needed for the SDK path.

The fixtures [import-kernel32.def](import-kernel32.def) and [import-msvcrt.def](import-msvcrt.def) can independently generate the checked-in import archives using LLVM 19:

    llvm-dlltool -m i386:x86-64 -d import-kernel32.def -l import-kernel32.lib
    llvm-dlltool -m i386:x86-64 -d import-msvcrt.def -l import-msvcrt.lib

The normal verifier consumes these checked-in fixtures, checks the actual PE image against explicit short imports, exercises managed full-archive locking, upgrades, ordinal/DIR64 images, long names and 19 refusal cases in the current regression (22 in the original import-only receipt). [Dual-generation receipt](../../windows-x64-coff-import-archive-abi-acceptance.json) records Linux Win64 ABI acceptance, not native Windows OS.


## Ordinary COFF static archive selection

A canonical AMD64 COFF member can supply an unresolved strong external, recursively pulling additional ordinary members from the same or another archive. Explicit object definitions and explicit imports take priority; candidates are visited in input/member order until no new member is needed. Import selection follows the static closure, including imports demanded by selected ordinary members. Unselected members and archive index records do not contribute to the image. The same eight-selected-object limit applies. Selected ordinary archive members participate in the bounded COMDAT selection profile below.

The checked-in `static-recursive.lib` was created with LLVM 19 `llvm-lib` from the leaf, provider and unused canonical COFF objects defined in `verify-imports.py`, in that order. The provider references the leaf, which must be selected on a later scan. The verifier checks exact equality to the explicit-object build, mixed ordinary/short-import archives, separate archives, actual execution, managed source packages, unused-member lock changes, upgrades and old-lock replay. [Double-generation acceptance](../../windows-x64-coff-static-archive-abi-acceptance.json) uses the Linux Win64 ABI harness; native Windows OS acceptance remains separate.

## Extended PE import directory (four to six imports)

At that stage the native multi-object linker accepted up to six named or ordinal function/data imports, with at least two selected ordinary COFF objects; selected imports have their own separate directory limit. The established CWP4/CWP5 carriers are unchanged; import records, ordinal markers and IAT/ILT slots retain their format. For one to three imports the original PE layout is retained. For four to six, the import descriptor directory starts at RVA 0x1348, including both built-in descriptors and the terminator. Names occupy the vacated 128-byte descriptor area at RVA 0x1000; repeated DLL names share one string. New IAT slots start at 0x1120 and ILT slots at 0x11a0, in 16-byte pairs. In that compact profile oversized name pools and excess imports failed before publication; malformed records continue to fail. Runtime resolution is by the host Windows loader.

The public native managed workflow accepts locked short-import archives and ordinary objects in this profile. CWP5 additionally supports actual DIR64 sites. Verification: `python -B verification/fixtures/win64-coff-provider/verify-imports.py` and [two-generation SDK receipt](../../windows-x64-coff-wide-import-abi-acceptance.json). The Linux harness validates Win64 calls and relocated PE images at three load bases, not Windows OS loading.


## Selected archive members with COMDAT

Ordinary COFF archive members may contain the supported COMDAT contributions:
NODUPLICATES, ANY, SAME_SIZE, EXACT_MATCH, associative children, LARGEST and
NEWEST. Only members selected by unresolved strong external demands
participate. After each extraction, selection is recalculated in stable
object order so a later selected larger or newer root can replace the
previous winner and its entire associative cohort. External references from
retained ordinary sections rebind to the selected definition. Unselected
duplicates do not affect the executable; selected incompatible groups and
invalid association graphs are refused.

The native managed workspace consumes complete locked archive source
emitters, supports exact raw/managed parity, upgrades 32 to 33 and recreates
the previous executable from its original lock. The fixtures exercise
independently demanded members, two archives and 18 rejection checks across
three entry points. See the [double-generation SDK receipt](../../windows-x64-coff-archive-comdat-abi-acceptance.json).
The Linux Win64 ABI harness is not an actual Windows OS test.


### Historical sixteen live inputs in one closure

At that historical release the packet entry cap and expanded link cohort cap were both sixteen,
shared by the linker and native workspace resolver. At that point expanded ordinary
COFF objects and selected short-import records count together; the
separate six-import limit and then-existing 16 sections per object were independent; the historical
1 MiB aggregate input cap has since been removed. Archive selection still follows unresolved strong externals
recursively and recomputes COMDAT winners after each extraction.

The acceptance fixture builds a live application + fifteen-function
chain (every object participates), including reverse-order static
archive selection and two archives. It resolves a mixed source/prebuilt
transitive package graph, a single 15-entry package, and a source
archive through the public workspace entry. Dependency and archive
upgrade both change execution 40 → 41; original locks reproduce 40.
Another graph combines thirteen actual COFF objects and three resolved
DLL import records. Explicit/archived inputs yield the same program
and execute the imported functions. A seventeenth entry or expanded
member was refused before publishing output; invalid/tampered locks also
fail. See [dual-generation SDK acceptance](../../windows-x64-coff-sixteen-sdk-acceptance.json).
The run is Linux Win64 ABI, not a Windows OS test.


## Compiler-produced COFF files

The native multi-object linker reads the ordinary COFF section and relocation
offsets, rather than requiring all raw sections before all relocation tables.
Occupied file ranges must be disjoint, bounded between the headers and symbol
table, and separated only by zero padding. Empty default .text/.rdata/.data/.bss
sections may carry section-definition auxiliary rows but are omitted from
the image; normal definitions and relocation targets cannot occupy them.
IMAGE_SYM_CLASS_FILE rows (including multi-row filename auxiliaries) are
validated as inert metadata and cannot participate in symbol resolution.

The six checked-in `compiler-objects/*.obj` files are original LLVM Clang
19.1.7 AMD64 COFF outputs, in ordinary and function/data-section COMDAT modes.
Generate from the same directory using:

```sh
clang --target=x86_64-pc-windows-msvc -O2 -ffreestanding \
  -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables \
  -fno-addrsig -c compiler_fixture_application.c -o app.obj
```

Apply the same flags to helper.c and state.c, with
`-ffunction-sections -fdata-sections` for the three split objects.
`ar crs dependency.lib state.obj helper.obj` builds the recursive static
archive fixture. The native linker consumes the original bytes, including
COFF metadata, directly and through locked mixed-source packages. This
profile covers the supported code/data/BSS and relocation classes; it
includes the bounded address-significance and version-1 unwind metadata profiles described below.
[Dual-generation Linux Win64 ABI acceptance](../../windows-x64-compiler-coff-abi-acceptance.json).


## Tentative COFF storage (COMMON)

A section-zero external data symbol with nonzero Value represents a
tentative definition of that size (ordinary fixed profile: length checked against the signed aligned image extent; CWP3–6 retain their 65,534-byte contribution cap). The native linker
merges selected same-name definitions using the maximum size, reserves
16-byte-aligned zero-filled RW virtual storage, and resolves ordinary
REL32 and initialized address references to that shared allocation.
An independently selected strong writable definition of sufficient
extent takes precedence; conflicting function/absolute/read-only or
undersized definitions and duplicate strong definitions are refused.
COMMON-only archive members can satisfy unresolved strong symbols.
An already-selected tentative definition satisfies archive lookup, so
an otherwise unneeded strong archive member is not pulled in.
Image size and relocation bounds are checked; no over-aligned common
storage is inferred from a size-only COFF record.

The `common-objects` fixtures are original LLVM 19 AMD64 COFF objects
built with the compiler flags above plus `-fcommon`; the three GNU
archives are built from large/small, only, and strong members using
`llvm-ar --format=gnu crs`. Run `python3 verify-common.py` or
`verify-sdk-rebuild.py` for dual-generation managed verification.
[Acceptance](../../windows-x64-coff-common-abi-acceptance.json) records
same-name merging, actual memory reads and writes, initialized pointer
relocations, ASLR, package upgrade and exact old-lock replay.

## LLVM address-significance metadata

The native multi-object COFF linker recognizes the exact
`.llvm_addrsig` link-remove section (one-byte alignment, no relocations,
one section auxiliary record). It accepts empty tables and
canonical u32 ULEB128 indices within the actual symbol table. Indices must identify primary, non-absolute, non-metadata
symbols. Metadata participates in raw-file range validation but is
excluded from PE image layout, symbol definitions, relocation targets,
weak aliases and COMDAT selection. Identical-code/data folding is not
performed, so retaining distinct contributions preserves address significance.

The original LLVM 19 `addrsig-objects` fixtures use the compiler flags in
the preceding section with `-faddrsig` instead of `-fno-addrsig`.
The wide fixture has 130 named globals and references symbol row 139,
requiring a real two-byte entry. The reference `*-plain.obj` pair is
built with `-fno-addrsig`; both builds produce identical PE bytes.
The genuine helper/state archive uses `ar crs`. The managed test
upgrades from ordinary metadata-bearing objects to a wide source
package, then replays the original lock byte for byte. Run
`python3 verify-addrsig.py`; the double-generation SDK verifier includes
the same suite. [Acceptance](../../windows-x64-coff-addrsig-abi-acceptance.json)
is Linux Win64 ABI testing, not Windows OS acceptance.

## Version-1 unwind metadata and PE exception directory (CWP6)

The fixed-address multi-object profile recognizes ordinary or associative
COMDAT `.xdata` / `.pdata` contributions, aligned to four bytes. Each procedure
record has three same-object ADDR32NB section-relative relocations. The
exclusive end may equal the code contribution's length. The linker validates
version-1 unwind codes and indexes actual record boundaries, drops metadata with discarded
COMDAT roots, heap-sorts and validates non-overlapping procedure ranges by final code RVA,
and emits a CWP6 carrier. The four trailer words after RX and initialized RW
are code end, xdata start, xdata size and pdata start (payload-relative).
The independent PE writer validates the same bounds and emits the exception
directory and a distinct dynamically sized read-only `.pdata` section. No fixed procedure-row quota remains. The xdata bytes remain in
the merged RX contribution, with their original RVAs preserved.

The [Microsoft x64 unwind format](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64) defines the record layout. The bounded metadata profile accepts non-handler prolog records
(PUSH_NONVOL, ALLOC_SMALL/LARGE, SET_FPREG, SAVE_NONVOL and SAVE_XMM128,
including their FAR encodings). Exception/termination handlers, chained
unwind records, machine frames, and combining CWP6 with ASLR or DLL imports
are outside this profile and are rejected. The built-in application call
stub has no unwind entry. This is metadata linkage, not a claim of
Windows OS exception dispatch or validated stack-unwinding semantics.

The original Clang 19 fixtures in `unwind-objects` use
`-funwind-tables -faddrsig -ffreestanding -O2 -fno-stack-protector`;
the framed examples add `-fno-omit-frame-pointer`, split examples add
`-ffunction-sections -fdata-sections`, and C++ inline examples add
`-fno-exceptions -fno-rtti`. The assembly fixture also executes register and XMM saves. The unified workspace emitter is compacted using its existing scalar delta instructions, originally keeping source size below the former 2 MiB native rebuilder bound. The native rebuilder now streams these opcodes with a checked, dynamically grown PE output. The output is independently readable by
`llvm-readobj --unwind`. Run `python3 verify-unwind.py` for exact record
checks, sorted table, discarded COMDAT, private RW data, raw/managed
builds, malformed data/carriers and old lock replay.
[Acceptance](../../windows-x64-coff-unwind-abi-acceptance.json)
uses the Linux Win64 ABI harness, not Windows OS unwind execution.


## Dynamic CMX1/CMX2 packet and managed object capacity

Raw CMX1/CMX2 packets and the object suffix of CWB3 are exact private
snapshots read in chunks with checked geometric allocation. The linker
retains pointers into that immutable snapshot instead of copying the whole
packet into a fixed array, and output PE template storage is independent
of input length. Archive decimal sizes are validated against u32 and each
member is checked against the actual packet range. The native managed entry
re-opens each approved object/source, hashes the exact snapshot, counts
and decodes canonical byte-emitter output without executing arbitrary source,
then grows the packet based on the real encoded sizes. caolib's explicit
raw packet and locked/bundle routes likewise use actual file length and
u32 CWA1/CWB3 representation checks rather than a 64 KiB object quota.

[Acceptance](../../windows-x64-coff-wide-cmx-abi-acceptance.json) exercises
the old 1 MiB boundary on both sides and 2 MiB+1; a 5,303,782-byte CMX1
archive cohort (three selected objects, 64 unused members, including a
selected member above 1 MiB) constructs the same 44-byte carrier
as its small equivalent. The 5,303,789-byte CMX2 profile additionally executes
at preferred and alternate image bases in the Linux Win64 ABI harness.
A managed source-emitter package of 6,606,341 bytes generates a 1,100,390-byte
packet and upgrades actual execution 32→33 while retaining exact old lock
replay. Direct/split, freshly locked, reviewed/replayed, managed and caolib
raw/locked/bundle paths all execute; corrupt lengths, malformed archive
members, tampered snapshots, stale locks and allocation failure are refused.

This is **input and archive capacity**, not a larger mapped image: the
then-existing 16 live input/expanded cohort count, section/symbol/relocation and
archive-record counts, then-bounded 64 KiB CMX image, fixed scalar-pair ABI,
legacy single-COFF profiles and separate compiled source-bundle
constraints remain. The native linker is still not a general-purpose
Windows loader/linker. Windows test results are Linux Win64 ABI, not Windows OS.

[Full two-generation native COFF SDK](../../windows-x64-coff-wide-cmx-sdk-acceptance.json)
rebuilds the compiler and all eleven native tools from the previous Cao
generation in empty PATH, and exercises the large CMX1/CMX2 test from the
rebuilt G2. [Zig manager builds](../../windows-x64-coff-wide-cmx-manager-rebuild.json)
reproduce both the original build flags and two byte-identical new builds
on four targets; the Linux managers run actual package/lock/build checks
under native x64 or QEMU. The Windows manager remains a cross-built PE,
not a native OS run. [Full x64/Win64 regression](../../workspace-replay/win-wide-cmx-sdk-regression.json)
includes 53,568 integer and linalg comparisons, old package/lock paths
and the separate narrow COPY checks.


### Dynamic object cohort capacity

The fixed sixteen-entry and combined selected-object/import quota is
removed. Top-level CMX1/2 count is checked against actual frame length
(at least 24 bytes per length-prefixed record), and each validated
ordinary object is appended to a geometric vector, including objects
extracted recursively from archives. Section-order storage uses the
actual selected section count. The managed resolver collects the
selected manifest rows dynamically and sorts by object entry name before
checking each private payload snapshot and appending to the exact CMX
packet. Old packet and CWB3 formats, ordering and approval rules remain.
The independent six-import directory, archive candidate, per-object
section/symbol/relocation limits and fixed ABI remain; the ordinary 64 KiB linked image quota was subsequently removed. See [cohort acceptance](../../win64-object-cohort-capacity/README.md) and [ordinary image capacity](../../win64-cmx-image-capacity/README.md).

### Dynamic ordinary COFF section capacity

The CMX parser now allocates its section table and raw/relocation span scratch from actual ordinary COFF counts. The supported maximum is the signed positive section-symbol range 1–32,767, not a fixed 16-entry table. Auxiliary presence and association traversal are per-section; iterative memoized COMDAT roots avoid the old bit mask, and raw-span and stable selected-section ordering use heap sorting. Section ordering retains input order for equal names. BigObj and additional section classes are not introduced. The ABI and CWP/CWB envelopes are unchanged. [Focused tests](../../win64-section-capacity/README.md).

### Dynamic archive candidate capacity

The historical 4,096 aggregate ar-record cap and fixed ordinary/short-import candidate tables were replaced by actual validated candidate vectors. Existing order and recursive extraction semantics remain; unused candidates are still parsed and rejected if malformed. The final selected import count is independently limited. See [focused acceptance](../../win64-archive-capacity/README.md).

## Dynamic selected DLL import table (CWP7/8)

The six-selected-import and fixed name-pool limits of CWP4/5 have been removed by the expanded profiles. For valid compact inputs, CWP4/5 output is byte-identical. CWP7/8 keep the same frame structure with new magic and computed RX RVAs, original SDK IAT at 0x1080, contiguous selected IAT from 0x1120, dynamically placed ILT and descriptors, exact initialized .idata extent and relocated RX/RW/DIR64. See [dynamic import capacity](../../win64-import-capacity/README.md) for direct, independent PE writer, archive selection and locked native/caolib validation. The 31-byte symbol/DLL record fields and supported import/relocation profiles are independent limits.

## Exact import lookup and duplicate index

Selected import order and all CWP4/5/7/8 formats remain unchanged. Explicit and complete selected cohorts use independent sorted exact-name and DLL+ordinal keys, with binary lookup. Archive short-import demand checks the existing object symbol indexes for direct and IAT spellings, and preserves the explicit pin and duplicate-demand rules. The independent expanded PE writer checks exact key uniqueness by sorting its validated records. [Acceptance and same-input benchmark](../../win64-import-index/README.md).

## Actual-length COFF symbol and grouped section names

Raw symbol names and CMX symbol/grouped contribution names no longer impose a 63-byte limit. The CMX parser references exact immutable input slices; sorting and comparisons include all bytes and length, including COMDAT/auxiliary and recursive archives. The short-import fixed record names remain a separate format limit. See [dynamic COFF names](../../win64-coff-name-capacity/README.md).

## Variable short-import records (CWP9/CWPA)

The 31-byte symbol/DLL fields of the previous compact profiles are no longer a linker name quota. New variable records use actual lengths, ordinal and zero-padded bytes; CWP9 fixed and CWPA ASLR share the previously scalable PE import layout. Existing valid CWP4/5/7/8 bytes are preserved. See [variable short-import names](../../win64-variable-import-names/README.md) for the wire format, real DLL reference, test-only huge identifiers and locked build verification.

### Full-width COFF section IDs / BigObj

CMX1/CMX2 accepts ordinary LLVM COFF IDs through 0xfeff and AMD64 BigObj version 2 with 32-bit section and auxiliary association indices. The historical 32,767 boundary above is superseded. The native declared-object, archive and locked routes share the parser; raw canonical single-object CWP1/2 is not extended to BigObj. [Reproducible fixtures and acceptance](../../win64-bigobj/README.md).
