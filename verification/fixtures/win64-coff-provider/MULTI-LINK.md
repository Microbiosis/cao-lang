# Native multi-object AMD64 COFF linking

`cao-coff-multi-link.exe` reads a binary CMX1 packet on stdin:
four bytes CMX1, little-endian u32 object count (2–8), then a
little-endian u32 byte length and exact COFF bytes for each object.
The entire input is at most 1 MiB. There is no trailing data.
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
including every constituent byte and order. It supports one nonempty
section of each .text, .rdata, .data and .bss per object, canonical contiguous
raw data followed by relocation tables, then symbol/string tables,
256 symbol rows and 256 relocations per section, 65536 total linked bytes.
Static and strong external symbols (short or canonical 9–63 character
long names), ordinary section definition auxiliary rows, forward/backward
references and cross-object RO data references are accepted. Every
undefined external row must resolve even when unused. Every duplicate
strong definition fails; relocation addends must remain within the
defining section. Invalid frames emit no bytes. It does not implement
arbitrary COFF layouts, weak definition selection beyond the explicit alias profile below, COMDAT,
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
The existing 2–8 object / 1 MiB input and fixed scalar-pair ABI limits
still apply. Four/eight independent objects, transitive package selection,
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

CMX1 accepts IMAGE_SYM_CLASS_WEAK_EXTERNAL (105) with one canonical auxiliary row: TagIndex identifies a defined primary symbol in the same object, Characteristics is IMAGE_WEAK_EXTERN_SEARCH_ALIAS (3), and remaining bytes are zero. A unique compatible strong external overrides the alias, regardless of input order. Without a strong definition the declared local fallback is used. The bounded profile rejects undefined/auxiliary/weak fallback targets, incompatible typed functions, ambiguous repeated unresolved weak aliases from distinct objects, duplicate strong definitions and all other search policies. No automatic archive search, chained aliases or general COMDAT selection. Both REL32 calls and initialized ADDR64 data pointers execute; changing only an independently versioned Cao emitter package switches the weak function to its strong override (26 to 32, old lock 26). Eleven malformed packets are rejected at all three public link entry points. See the full double-generation [Linux Win64 ABI receipt](../../windows-x64-coff-weak-alias-abi-acceptance.json); this is not Windows OS acceptance.
