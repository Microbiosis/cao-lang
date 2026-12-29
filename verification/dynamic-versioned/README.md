# Linux x86-64: Functions, data, and GNU symbol versions

Append one or more `--shared PATH.so` options to the ordinary locked
native build or `caolib deps-exe --provider-objects`. The linker reads
the explicitly supplied ELF files. The executable records each selected
library's SONAME. If the library has no DT_SONAME, it records the supplied
filename only, not its build directory. Ensure the runtime loader can find
that filename. Duplicate effective library names are rejected. Discovery uses PT_DYNAMIC with SysV or GNU hash
metadata, not a section table; GNU symbol versions work even when a
packaging tool has removed section-header references. Up to eight dynamic imports total and eight DSOs
are supported. Intended for trusted build inputs. The object locks
do not pin shared libraries and the system loader applies standard
ELF symbol lookup and interposition, not per-DSO isolation.

* A regular ELF external function call becomes a native GOT thunk.
  A GNU IFUNC export also works as a function import, including with an
  explicit GNU version. glibc runs the resolver at load time; the linker
  neither executes the resolver at build time nor treats it as data.
  The canonical RIP-relative indirect CALL and JMP from `-fno-plt`
  also work when their relocation is plain GOTPCREL. They branch to the
  linker's in-image thunk for a shared function, or directly to a
  statically resolved code symbol. The dynamic object's real GOT slot
  remains subject to the system loader's symbol binding.
* A PC-relative PIC MOV to an imported data address retains the original
  register and instruction. The final linker redirects it to the GOT
  slot for the real DSO object. The DSO must export a data object, and
  only the validated x86-64 RIP-relative 64-bit MOV form is supported,
  with either REX_GOTPCRELX or the plain GOTPCREL relocation emitted when
  assembler relaxation hints are disabled. Other plain GOTPCREL
  instruction forms outside the validated MOV, CALL and JMP cases are
  rejected, as are noncanonical addends and out-of-bounds operands.
  It can address writable objects; no copied data or accessor is needed.
* An ELF reference `name@VERSION` must match that GNU version definition.
  A bare name can select a default version. The result expresses the
  dependency through standard DT_VERNEED and DT_VERSYM entries.

The stage rejects unresolved and ambiguous symbols, unsupported
relocations, a ninth import and nonexistent versions. No general
symbol interposition policy, arbitrary TLS models, COPY relocation, arbitrary absolute data
pointer initializer, PIE, or transitive dependency search is implemented.
The loader remains system glibc. The Cao SDK recreates the native tools
from executable byte emitters; readable C/assembly references are for
development and do not run when linking a user program.

Run the integrated regression:

    bash verification/dynamic-versioned/verify.sh
    CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh
    CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh
    CAO_TEST_NO_SONAME=1 CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh
    CAO_TEST_IFUNC=1 CAO_TEST_NO_SONAME=1 CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh
    CAO_TEST_PLAIN_GOT=1 CAO_TEST_IFUNC=1 CAO_TEST_NO_SONAME=1 CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh
    CAO_TEST_BRANCH_GOT=1 CAO_TEST_IFUNC=1 CAO_TEST_NO_SONAME=1 CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh

GNU tools create independent ELF fixtures only. Both actual build paths
run in empty PATH; their executable bytes must match. The same program
calls multiple functions, reads and writes exported DSO data and requests
a non-default version while another version of the same function is
present. Replacing data in a DSO changes output without rebuilding.
The wide run checks all eight imports and rejects a ninth. The
sectionless run uses both hash formats and rejects unmapped dynamic-table
pointers. The no-SONAME run moves the linker input away and runs against a
separately located copy, without embedding the build path. The IFUNC run
substitutes a different resolved implementation in the shared library
and checks that both executables give the new result without relinking. The lower-level `verification/dynamic-many/verify-writer.sh` additionally exercises
eight independent DSOs.

### Unique weak exports

A DSO may supply a unique weak function or data definition for a normal
strong reference. This includes a weak default GNU version. When more than
one eligible DSO exports the name, Cao still refuses the ambiguous build
regardless of order or binding strength. Direct calls to undefined weak imports remain rejected. The separate optional weak GOT-pointer route below preserves runtime lookup rather than silently fixing a pointer to zero.

The combined regression uses a plain unversioned reference to select
`cao_choice@@CAO_2`, weak function and writable weak data exports, and
sectionless libraries. It checks ambiguity in both input orders and that a
nondefault-only version cannot satisfy the plain reference:

    CAO_TEST_WEAK_EXPORT=1 CAO_TEST_DEFAULT_VERSION=1 CAO_TEST_NO_SONAME=1 CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh

### Native dependency lock interoperability

Set `CAO_TEST_NATIVE_WORKSPACE_TOOLS` to a directory containing the trusted
`cao-workspace-range`, `cao-workspace-replay`, and `cao-integrity` tools.
The fixture then resolves a stable requirement to a package with build
metadata using the native range tool, compares the lock against caolib,
and passes the native lock to the ordinary `caolib deps-exe` dynamic path.
Combine this switch with the weak or IFUNC regression above. This tests
lock interoperability; it does not make the native source-fragment
`cao-workspace-build` an ELF object or shared library linker.

### Build-time DSO pinning

`--shared-pin /absolute/lib.so SHA256` may be repeated (no mixing with other suffixes). The native driver snapshots each ET_REL input and DSO, validates a lowercase 64-digit SHA-256 for each pinned DSO, then discovers symbols from those same private bytes. The original basename is retained for DSOs lacking SONAME. The native workspace many entry accepts the same suffix. The pin is **build-time only**, not a runtime loader policy. Run `CAO_TEST_DSO_PIN=1 bash verification/dynamic-versioned/verify-many.sh WORK_G1 WORK_G2 LINK_G1 LINK_G2` for pinned parity and rejection fixtures.

### Optional weak GOT imports

The bounded native automatic/pinned DSO routes admit default-visible unversioned undefined weak symbols only through canonical RIP-relative GOT pointer loads. The writer emits WEAK GLOB_DAT records (OBJECT/FUNC/NOTYPE); an absent symbol is zero at runtime, while a replacement DSO may resolve it to real data or code. Unmatched optional references do not add dependencies: each supplied DSO must still match at least one resolved import. Direct weak calls, strong/weak declaration conflicts, unversioned weak references matching versioned exports, and conflicting symbol types remain rejected. Run `verify-weak-imports.sh LINK_G1 LINK_G2 [WORK_G1 WORK_G2]` for the object/data and function pointer lifecycle with pinned native workspace parity.

## Strong function pointer imports

Automatic DSO discovery and build-time pins support canonical RIP-relative
MOV GOT address loads for strong functions, including GNU-versioned symbols.
A function with both branches and address-taking references has one dynamic
STB_GLOBAL/STT_FUNC GLOB_DAT slot. Branches use a generated JMP stub and
address loads use that same loader-resolved slot; separate object files see
the same actual function address. Pointer-only imports are also accepted.
The loader still resolves DSO bytes at runtime. Noncanonical memory operands,
missing strong symbols, conflicting types and explicit private-marker spoofing
are rejected; no arbitrary dynamic address relocation is implied.

Run `verify-function-pointers.sh LINK_G1 LINK_G2 WORK_G1 WORK_G2` for four
independent objects, ordinary/versioned functions, direct/GOT/indirect calls,
address equality, DSO replacement, and pinned workspace parity.

## Strong initialized writable pointer imports

The native automatic/pinned DSO path also accepts
`R_X86_64_64` into aligned, initialized writable data slots for strong
function and object imports, including GNU-versioned functions and data. Function addends must be zero;
positive object addends must be smaller than the pinned/discovered DSO
symbol size and at most 0x7fffffff. Multiple
cells and canonical GOT loads share the same import symbol. The prelinker
claims each eight-byte slot; the writer independently verifies the slot
is inside a file-backed RW PT_LOAD, aligned and not overlapping another
patch, validates the carried addend, clears the slot, and emits actual
R_X86_64_64 RELA records (the original input slot must be zero).
The expanded table supports up to 32 total pointer references per import
(GOT loads plus initialized cells), and the fixture exercises 33 address
cells across three symbols. Invalid data/function addends,
RO/RX, BSS, overlapping or unaligned slots remain outside the profile.
Runtime resolution uses the host loader, not a Cao-owned dynamic loader.

Run `verify-initialized-pointers.sh LINK_G1 LINK_G2 WORK_G1 WORK_G2` for
four objects, direct/GOT/pointer calls and data writes, DSO replacement,
pinned workspace parity, slot limit and refusals. The optional
`CAO_TEST_INITIALIZED_POINTERS=1` or `CAO_TEST_INTERIOR_POINTERS=1` variant of
`verification/workspace-replay/verify-x64-managed-dso.py` exercises
declared independent object and DSO source packages, upgrade and old-lock
replay. See [initial acceptance](../linux-x64-sdk-replay/dynamic-initialized-pointer-acceptance.json) and [interior pointer acceptance](../linux-x64-sdk-replay/dynamic-interior-pointer-acceptance.json).

## Initial-exec TLS imports

The native automatic/pinned DSO path accepts strong STT_TLS imports for canonical RIP-relative MOV GOTTPOFF relocations, with addend -4 and zero displacement. DSO discovery verifies the unique PT_TLS template and symbol extent; the prelinker claims each instruction and the writer emits a shared TPOFF64 loader relocation and DF_STATIC_TLS. The test executes actual FS-relative reads/writes, cross-object offset identity, initialized and zero-fill TLS, and versioned TLS from two sectionless DSOs. The host loader provides the thread offset; no general TLSGD/TLSDESC/local TLS/weak TLS support is implied.

Run verify-tls-imports.sh LINK_G1 LINK_G2 WORK_G1 WORK_G2 and CAO_TEST_TLS_IMPORTS=1 verification/workspace-replay/verify-x64-managed-dso.py for native locked workspace parity, source package upgrade and old-lock replay. See [acceptance](../linux-x64-sdk-replay/dynamic-tls-acceptance.json).

### Explicit versioned weak GOT imports

A weak reference explicitly named `symbol@VERSION` may use the same canonical GOT load when the supplied DSO exports that exact version and matches the symbol type. Unlike an unversioned optional lookup, an absent explicit versioned export at build time is an error. The writer records a weak dynamic symbol with a non-weak GNU version requirement; the runtime loader can return zero if the export disappears but the required version node persists. Version downgrades remain rejected; direct calls and typed initialized cells are covered by the separate profiles below. Run `verify-versioned-weak.sh LINK_G1 LINK_G2 [WORK_G1 WORK_G2]` for exact non-default version selection, live replacement, pinned workspace parity and rejection tests. The declared source-package graph is exercised by `CAO_TEST_VERSIONED_WEAK=1 python3 verification/workspace-replay/verify-x64-managed-dso.py WORK_G1 WORK_G2 LINK_G1 LINK_G2` (two DSOs, versioned weak function and data, upgrade and exact old-lock replay).

### Bounded COPY relocations (fixed ET_EXEC)

The automatic/pinned DSO router admits strong, default-visible, naturally aligned 4- or 8-byte STT_OBJECT exports in a writable PT_LOAD (initialized or zero-filled), selected by exact symbol/version and exclusively R_X86_64_PC32 code references. Supported instructions are canonical RIP-relative scalar MOV load/store of matching width and REX.W LEA address-taking, with -4 addends and zero placeholders. The prelinker records exact patch sites, the native dynamic writer independently validates the opcode and claims, allocates one initialized RW slot per symbol, defines its dynamic symbol with the slot address and size, and emits R_X86_64_COPY. The host loader transfers the initial bytes and redirects eligible DSO references to the executable's copy. Mixed GOT/absolute/PC32 modes, protected/weak/wrong-size exports, malformed instructions, and explicit private marker spoofing are rejected. This is not arbitrary dynamic linking, aggregate COPY, PIE, or runtime DSO byte pinning.

Run verify-copy-imports.sh LINK_G1 LINK_G2 WORK_G1 WORK_G2 for native direct and pinned workspace tests, including cross-object and DSO address identity, real writes, BSS, versioned non-default data, replacement and rejection cases. CAO_TEST_COPY_IMPORTS=1 verify-x64-managed-dso.py checks the declared source package graph. See ../linux-x64-sdk-replay/dynamic-copy-acceptance.json.


### Optional initialized writable pointer imports

A typed weak function or object can initialize a zero-filled, aligned
file-backed writable 64-bit cell via `R_X86_64_64` (zero addend).
The prelinker and writer validate the same bounded marker as GOT address
loads, preserving weak ELF binding and the exact selected GNU version.
The loader supplies the address or zero when absent. Pointer-only imports,
mixed GOT address loads, and guarded direct, indirect and tail calls share
the same dynamic symbol. Untyped weak initialized cells, nonzero addends,
RO/RX/BSS slots, overlaps and misalignment are rejected. The application must
guard null before use; an explicit versioned lookup still requires a matching
pinned export at build time.

Run `verify-weak-initialized.sh LINK_G1 LINK_G2 WORK_G1 WORK_G2` with
`CAO_WEAK_POINTER_VERSIONED=0` and `=1`. The declared source package graph
uses `CAO_TEST_WEAK_INITIALIZED=1` with `verify-x64-managed-dso.py`. See
[acceptance](../linux-x64-sdk-replay/dynamic-weak-initialized-acceptance.json).

### Byte and halfword COPY objects

The fixed-address automatic/pinned COPY profile also accepts strong 1- and
2-byte objects. The prelinker and dynamic writer independently match the
canonical RIP-relative byte MOV, operand-size-prefixed word MOV, and
MOVZX/MOVSX loads (including the bounded REX register forms) to the exact
export width. REX.W LEA still takes the address of any supported size.
The same sized executable dynamic symbol, loader COPY slot, GOT-to-LEA
relaxation and checked initialized interior pointers preserve address identity.
Word MOV cannot masquerade as a 4-byte access. This does not decode arbitrary
x86 instructions, support aggregate COPY, or introduce PIE.

Run `verify-copy-narrow.sh LINK_G1 LINK_G2 WORK_G1 WORK_G2`.
The declared-source profile is
`CAO_TEST_COPY_NARROW=1 python3 verification/workspace-replay/verify-x64-managed-dso.py WORK_G1 WORK_G2 LINK_G1 LINK_G2`.
See [acceptance](../linux-x64-sdk-replay/dynamic-copy-narrow-acceptance.json).
