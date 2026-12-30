# Three independently locked ELF objects, ARM64 and RISC-V64

`cao-prel-link-trio` links an application, the target's native standard
library `number.uadd` implementation (service 1/method 27), and an independently
authored third-party provider. Both calls use actual ELF relocation records
against undefined symbols in the application. The library adds two u16s,
returns Cao status 6 on overflow, and preserves result register 0 on overflow
at its own ABI boundary. The example application exits with status 6 without
calling the third-party provider on overflow. Otherwise the third-party
function transforms the result and the application writes its two-byte
little-endian value. The RV64 example encodes local branches with fixed
in-section displacements so the only text relocations are the two external
PREL32 records; the verifier detects a broken branch by running both paths.

There are three authoring options: `--author-app`, `--author-stdlib`, and
`--author-provider`. CBI3 is the same layout as CBI2 with new magic.
CBL3 is the CBL2 layout with new magic, roles 1 (application), 2 (standard
library), 3 (third party), and the exact shared declaration:
```text
cao-abi-v2
number.uadd(u16,u16)->u16;status=u16
provider(u16)->u16
```
With no option, the native command accepts exactly three concatenated
records in role order and outputs plain ELF. Each record binds the three
snapshots (source, ABI, object) with independent SHA-256 digests. Hashes
are not signatures or proof of source provenance. The two provider roles
cannot be swapped, even if frames are independently re-locked.

The native command also accepts direct calls: AArch64 `R_AARCH64_CALL26`
on a canonical BL instruction and RV64 `R_RISCV_JAL` on a canonical JAL to
`ra`. It checks the instruction, relocation location and destination before
encoding the displacement. The direct-call fixture contains no PREL32
trampoline slots. The existing PREL32 type remains supported.

A third-party object may also contain one aligned 32-bit read-only
constant and a local PREL32 reference in its text. The linker checks the
object symbol, patch site and zero addend, then maps that constant in a
separate non-writable, non-executable load segment. This does not affect
objects without the read-only word.

A third-party provider may itself import and directly call the independently
locked standard-library function. The linker checks that the branch lives
in that provider's function, patches a backward displacement to the
standard library, and rejects other provider imports. The dependency
fixture keeps the read-only constant and checks that relocking a deliberately
different standard library changes the result twice, once per caller.

This remains a bounded three-role ABI: one code section per object, one
shared ABI, up to sixteen application relocations, up to sixteen provider
standard-library calls, and up to sixteen provider data references, all
with zero addends. Provider read-only, writable and zero-filled sections are
supported as described below; arbitrary object graphs are not.

```sh
# Set QEMU_BIN_DIR if the target runners aren't in /usr/bin.
bash verification/armrv-trio/build.sh --replay
python3 verification/armrv-trio/verify.py
python3 verification/armrv-trio/verify-ro.py
python3 verification/armrv-prel-lock/replay-native.py arm64 --trio --cache ./replay-cache
python3 verification/armrv-prel-lock/replay-native.py riscv64 --trio --cache ./replay-cache
python3 verification/armrv-trio/verify.py --rebuilt ./replay-cache
```
The replay from pinned Cao uses no C toolchain, assembler or external linker
to reconstruct the distributed tool and three object files from checked-in
Cao byte emitters. Development-only `--reference` uses Clang/LLD to regenerate
the machine-code references, including the library's assembly implementation.
It is not general high-level source compilation. Matching-target replay
rebuilds the linker itself. Actual native programs are exercised in QEMU, not
on physical hardware. Cases include carry, maximum u16, overflow, and
returning different data after reauthoring the changed provider; stale locks,
overlap and duplicate-provider relocations are refused.

### Public package-manager path

`python3 verification/armrv-trio/verify-workspace.py` creates an offline
registry with three source packages, resolves the application's two
dependencies, authors distinct CBL3 records for their Cao emitter source
snapshots, then invokes `caolib deps-exe --armrv-objects`. The linked result
must match the direct CBL3 route byte for byte. The test also checks correct
output and overflow, rejects incompatible target, swapped locks, a changed
resolved lock, changed package contents and a stale object, and leaves a
pre-existing executable untouched. Use `--matching-manager` to run the
matching caolib distribution under QEMU as well as the x86-64 cross path.
Pass `--direct-app` to test fresh and replayed locks with the direct-call
application instead of the PREL32 fixture. Add `--readonly-provider` to
exercise a separately mapped provider constant, including a changed constant
that may only be used with freshly authored locks. Or use
`--provider-dependency` to exercise both features with a provider whose
package manifest also requires the standard library. For isolated
instruction, image and runtime checks, run
`python3 verification/armrv-trio/verify-ro.py --provider-dependency`.

The same test also exercises explicit `deps-exe --armrv-author TARGET ABI`:
fresh package-authored objects yield the same ELF as pre-authored locks;
a changed provider returns 43 instead of 42 only with fresh dependency
resolution and freshly authored object locks. Wrong ABI, the stale
resolution and stale provider lock all fail rather than silently falling back.

### Isolated, matching-target package acceptance

After rebuilding both trio linkers with the two matching-target
`replay-native.py ... --trio --cache ./replay-cache` commands above, run:

```sh
python3 verification/armrv-trio/verify-workspace.py \
  --provider-dependency --target-only-rebuilt ./replay-cache
```

This stages a clean SDK with only the matching target's distributed package
manager and compiler plus the newly rebuilt trio linker. Both dependency
resolution and build run under the matching QEMU with an empty PATH. The
same program is built from existing object locks and by authoring fresh
object locks, and the test reruns after changing a provider and resolving a
new dependency lock. A subsequent standard-library update invalidates that
lock and affects both callers once the library is relocked. Removing the target compiler or rebuilt linker makes
the build fail without publishing a partial output. No x86-64 Cao tool,
host C toolchain, assembler or linker participates in those product steps.
Python stages test data; QEMU runs guest tools. The compiler and package
manager themselves are not rebuilt by this check, so this does not establish
full SDK self-hosting or physical-device acceptance.

### Repeated calls and fixed-width RISC-V calls

The application can contain relocation sites bounded by the verified ELF rows to the two
existing exports, including repeated calls to the same provider. AArch64
uses CALL26, and RISC-V accepts JAL or canonical fixed-width CALL/CALL_PLT
(AUIPC plus JALR using ra). The provider's calls to the standard library can also use the RISC-V pair. All sites must be disjoint
and fully contained in executable text; the source instruction and zero
addend are validated before applying any patch. RISC-V instruction shrinking is not supported; canonical RELAX
companion metadata is accepted as described below.

`verify.py` covers real assembler app and provider objects, the successful
repeated call, the overflow exit and rejected relocation inputs.
`verification/workspace-replay/verify-target-objects.py --multi-call-fixture`
exercises the same application through the public static build and lock
entry when supplied with an isolated matching SDK. This is still a fixed
three-role application, not an unrestricted ELF linker.

### Provider read-only data pools

A provider can have a non-executable, read-only data pool sized to its actual sections, aligned to a power of two from 4 through 64. The existing exported
32-bit `cao_provider_bias` may start at any aligned offset fully inside
that pool. At most sixteen zero-addend PC-relative records may target
it. Duplicate and overlapping records, nonempty placeholders, and
out-of-range exports are rejected during both lock authoring and linking.
The output retains a separate R-- load segment. This is still the
bounded three-object ABI, not a general arbitrary-symbol linker.

Run `python3 verification/armrv-trio/verify-ro.py --pool` with
`QEMU_BIN_DIR` set, or
`python3 verification/workspace-replay/verify-target-objects.py QEMU_BIN_DIR --without-manager --ro-pool`.
The fixture places the bias eight bytes into a 16-byte pool and reads it
twice through independently relocated references. The full workspace
upgrade changes the application result from 65 to 67 without changing
its source fragments.

### Named provider constants

Within the same bounded pool, up to sixteen distinct named global 32-bit
objects are accepted, with ASCII identifier names up to 63 characters.
Each of the existing sixteen PREL32 slots resolves its own symbol index;
two references need not land at the same offset. Duplicate names, aliased
offsets, reserved function names, wrong symbol types and out-of-bounds
objects fail both authoring and linking. Section-relative aligned array addends are supported by the multi-section extension below.

Run `verify-ro.py --named` and
`verify-target-objects.py QEMU_BIN_DIR --without-manager --ro-named`.
The former checks two relocated addresses and runtime overflow behavior;
the latter builds, upgrades one named constant and replays the new lock.

### Initialized writable provider data

The provider may also define an initialized RW- data pool, bounded like the
read-only pool. Text may refer to named data objects in either pool;
symbol names must be unique across both, while identical offsets in distinct
pools are valid. Text, R-- data, and RW- data have separate page-aligned load
regions. No region is writable and executable. TLS, cross-provider
data and data-to-data relocations are not covered by this profile.

Run `verify-ro.py --writable` and
`verify-target-objects.py QEMU_BIN_DIR --without-manager --writable-provider`.
The application calls the provider twice and observes its incremented counter;
a new process starts from the locked initial value. The workspace test upgrades
only the provider's initial counter and replays the approved lock.

### Zero-initialized provider storage

A provider can additionally have a NOBITS pool sized to its actual sections.
Its aligned zero-initialized storage extends the RW- load segment's memory
size but does not extend its file size. Code references its named objects
using the same checked PREL32 slots. The test reads and updates the final
word of a 4 KiB pool, beyond the file-backed page on 4 KiB mappings, while
also using independent initialized RW and read-only symbols.

Run `verify-ro.py --bss` and
`verify-target-objects.py QEMU_BIN_DIR --without-manager --bss-provider`.

### Repeated provider-to-standard calls

The bounded provider now supports up to 16 nonoverlapping standard-library
call sites in addition to up to 16 internal data references. On RV64, a
single provider may mix fixed-width CALL_PLT and JAL to the same export.
The native linker checks the full instruction span and rejects duplicate,
overlapping, out-of-function, unknown-symbol and nonzero-addend records.
A separate read-only data relocation can coexist with both calls.

Use `verify-repeat.py` for the real objects and changed-standard/provider
relocks, including the sixteen-call limit and refusal of seventeen calls; `verification/workspace-replay/verify-target-objects.py QEMU_BIN_DIR
--without-manager --repeat-provider` covers fresh workspace build, provider
upgrade, and byte-identical locked replay. Matching QEMU and empty PATH
exercise the guest binaries, not physical hardware. The producer remains
a bounded three-role ABI, not a generic ELF linker. Development references
are regenerated using an external compiler, but the distributed tools and
fixture object bytes replay through Cao emitters, without that toolchain.

### Multiple aligned data sections and bounded array references

The provider can have multiple ALLOC PROGBITS read-only and writable sections,
and multiple ALLOC WRITE NOBITS sections. The input section order is stable:
the native linker merges each class into its own dynamically sized pool, preserving
each section's 4–64-byte power-of-two alignment, emitting zero padding and
keeping NOBITS outside the file-backed image. Up to sixteen named global
default-visibility data objects are accepted. Object size must be positive,
a multiple of four, and contained within its **original** section, not padding
or a neighbor. Overlapping or duplicate objects are rejected. PREL32 references
may use a nonnegative, four-byte-aligned addend within the named object, leaving
at least four bytes accessible. Negative, out-of-object, misaligned, and
overlapping relocation records fail before authoring or linking.

The provider-sections fixture has two sections of each kind, six named data
objects and six independent relocations, including a +4 array reference. The
app calls it twice, reads both read-only values, increments both initialized
counters and both zero-initialized counters, and observes reset on a new
process. A single initial counter upgrade yields 99 → 101 for inputs 9, 10.

Run `QEMU_BIN_DIR=... python3 verification/armrv-trio/verify-sections.py` for
layout, actual runtime and refusal checks. Run
`python3 verification/workspace-replay/verify-target-objects.py QEMU_BIN_DIR --without-manager --multi-data-sections`
for fresh and locked workspace builds with the same objects. This is still
the three-role static ABI; other objects' data, data-to-data relocations,
arbitrary symbol linking and dynamic loading are not implemented by this step.

Development reproduction for this particular emitter pair used Zig 0.15.2
`zig cc -target aarch64-linux-musl` and
`zig cc -target riscv64-linux-musl -mcpu=generic_rv64+m -mabi=lp64`, with
`-Oz -ffreestanding -fno-builtin -fno-pic -fno-stack-protector -nostdlib -static -ffunction-sections -fdata-sections -Wl,--gc-sections,-s,-T,source/runtime/linux-armrv-pair.reference.ld`
and the trio reference S/C files; `verification/armrv-pair/emit.py` generated
the corresponding Cao sources. RV64IM is required by this development reference
(the generic RV64I-only compiler-rt multiplication path is not a valid build).
End-user reconstruction is the previous matching Cao SDK's native
`cao-sdk-rebuild --emit-native SOURCE OUTPUT`; neither the reference compiler
nor its linker is required by this path.

### Multi-section provider code

The bounded provider now accepts multiple executable PROGBITS sections with
power-of-two alignment between 4 and 64 and a checked U32 combined padded extent. It resolves additional named default-visibility
defined global function symbols in those sections. A function's extent must
fit its original section and not overlap another declared function. Direct
CALL26 (AArch64), JAL and fixed-width CALL/CALL_PLT (RV64) can target these
internal helpers; the helpers may themselves call the standard library.
Relocation offsets and widths are checked against the originating section,
before translation to the merged executable pool. Data and call relocations
continue to reject overlaps, wrong target symbols, or nonzero call addends.

The provider-multi-text fixture places its helper at a 32-byte aligned section
and its public entry at a separate 16-byte aligned section; the entry calls
back to the helper, which calls the standard library and reads PREL32 data.
Input 9,10 yields 47, then 48 after a newly locked bias upgrade. Run
`QEMU_BIN_DIR=... python3 verification/armrv-trio/verify-multi-text.py` for
author/replay and malformed records, and the matching workspace suite with
`--multi-text` for fresh and locked SDK builds. The canonical Cao byte-emitter
is rebuilt by the previous native SDK's `--emit-native` command with empty
PATH. The C/assembly files are development references, not runtime dependencies.
This is not yet arbitrary ELF linking: still three fixed ABI roles, with
additional functions confined to the provider; arbitrary cross-object
symbols, section-symbol relocations and dynamic loading are not supported.

### Multiple code sections in all three ABI roles

The application and standard-library object now use the same bounded
aligned code pool and named internal function resolution as the provider.
The app's ABI calls may originate in different valid code sections, and
its internal helper calls can resolve to other sections in that object.
The standard-library entry can call separately placed helper functions.
Each role has the same dynamically sized merged code and symbol/relocation
tables allocated from verified ELF row counts. Each relocation section is tied to its original code
section, and the relocation source and target function extents are
checked before translating to the merged pool. The two external ABI
entry symbols remain required for the application; the standard library
does not accept external imports. Internal helper names resolve in the
same object, not across the three objects.

The app-multi-text, stdlib-multi-text and provider-multi-text fixtures place
all public entries after independently aligned helper code. The app
calls its helper, which calls the standard library; the standard library
wrapper calls its own implementation; and the provider calls its own
helper and the standard library. ELF entry point and relative layout,
normal and overflow execution, fresh lock and upgrade 47 -> 48 are tested.
Run `QEMU_BIN_DIR=... python3 verification/armrv-trio/verify-all-text.py`
for all-role linking and negative records, and the workspace test with
`--all-multi-text` for native SDK fresh/locked/replay. Still not a general
ELF linker: arbitrary cross-object symbols, additional ABI roles, local
section-symbol relocations, data outside the provider and dynamic loading
remain unsupported.

### Additional named cross-object function calls

The three-role static ELF linker records additional named undefined global
function/NOTYPE symbols and associated branch relocations, bounded by the
verified ELF symbol and relocation row counts.
All additional imports must be referenced by a checked CALL26 (AArch64),
JAL or fixed-width CALL/CALL_PLT (RV64), within the caller's original
code section and a declared function, with zero addend and canonical
instruction placeholder. They resolve by name to exactly one defined
default-visible global function in a *different* locked object; the
result is applied relative to the final merged image. Duplicate function
or named data definitions between roles, a missing definition, or
call-to-data are refused before any output. Weak symbols, external data
imports, unsupported relocations, and additional object roles remain out
of scope. The per-object CBL3 author can validate an unresolved name
locally; only the final link can check its definition. The fixed ABI
contract is retained; the additional native machine-code calls do not
provide type/signature inference.

The cross-symbol fixtures have the app call provider_extra and the
provider call std_extra, in addition to the existing ABI entry calls.
Both new calls affect the resulting arithmetic. After a fresh provider
bias upgrade the same input 9,10 returns 54 -> 55. Run
`QEMU_BIN_DIR=... python3 verification/armrv-trio/verify-cross-symbol.py`
for real execution and negative records, including independently valid
individual locks with missing/duplicate/wrong-kind definitions. The
workspace test `--cross-symbol` additionally builds from source through
the public native SDK, changes the package and replays the approved lock;
a fresh well-formed package missing the required symbol must publish no
output. This expands cross-object resolution within three fixed ABI
roles, not arbitrary ELF or dynamic linking.

### Cross-role data symbols
The three-role static linker accepts individually aligned RO, RW, and BSS
data sections in APP, STANDARD, and PROVIDER, merges their permission
pools, and resolves explicitly typed, default-visible global STT_OBJECT
imports by name across objects. PREL32 / R_RISCV_32_PCREL refer to a
zero placeholder in code and a nonnegative four-byte aligned addend
within the original symbol extent. The final link guards missing,
duplicate, wrong-kind, and out-of-bounds targets. Each nonempty pool
still requires a local reference and each imported name must be used;
weak/implicit data imports, relocations in data sections, arbitrary
object counts, dynamic linking, and inferred package dependencies are
not supported. Code-level cross references between the three selected
objects do not introduce arbitrary cycles in the package resolver.

verify-cross-data.py exercises all three roles, read-only array offsets,
same-process writable/BSS communication across objects, a separate
32-byte aligned placement, overflow and restart behavior, and author
and replay rejection. The native workspace suite --cross-data test
adds package resolution, upgrade and locked replay. Matching QEMU is
not physical ARM/RISC-V hardware.

### Initialized data relocation origins

The three-role static linker now accepts bounded PREL32 / R_RISCV_32_PCREL
relocations whose origin is an aligned named cell in an initialized RO or RW
section. Both a local named data target and a named data import resolved in
another role are supported, including targets in BSS. It writes the signed
image-relative displacement after copying the input pools. The origin must
be zero before relocation, cannot overlap another entry, and the target
addend must stay in the exported symbol. The linker retains the existing
strict ABI and CBL3 lock boundary, pool and symbol caps, and fixed three roles.
This does not add dynamic linking or arbitrary ELF relocations.

`verify-data-origin.py` exercises RO→external RO array +4, RW→external
BSS, and RW→local RW (negative displacement), plus malformed origin,
invalid type/addend, missing symbol and stale lock. The public native
workspace verifier `--data-origin` uses the same input family.

### Fixed-address absolute data pointers

The same locked native linker supports R_AARCH64_ABS64 and R_RISCV_64
in initialized RO and RW sections of a fixed-address ET_EXEC image. A named
data cell contains an aligned, zero-filled eight-byte slot; local or named
cross-object RO/RW/BSS data targets are resolved before writing the actual
virtual address. Data addends can address individual bytes within the target's named extent. Mixed-width overlap, nonzero placeholder, invalid
alignment, bad target extent and stale lock fail without output.
PIE, dynamic relocations and unrestricted ELF remain
outside this profile.

Use `QEMU_BIN_DIR=/path/to/qemu/bin python3 verification/armrv-trio/verify-absolute-data.py`
and `verification/workspace-replay/verify-target-objects.py QEMU_DIR --absolute-data --without-manager`.
The [incremental acceptance](absolute-data-acceptance.json) distinguishes
target QEMU execution from physical hardware and the two changed/replayed
tools from a fresh full SDK reconstruction.

### Fixed-address ABS64 function pointers

Initialized RO/RW slots may also point at an ordinary local or other object's
named function, or the fixed standard-library/provider ABI entry. Function
addends must be zero. The linker verifies the imported kind against the
definition and rejects missing or ambiguous names, malformed slots and stale
locks. The app calls four distinct function pointers, and its provider calls
the same standard-library pointer as the app; the encoded addresses agree.
Fixed ABI roles still constrain the executable. No PIE, dynamic relocation
or arbitrary machine-specific instruction relocation is added.

Run `verify-function-pointer.py` with `QEMU_BIN_DIR` and the public native SDK
fixture `verify-target-objects.py QEMU_DIR --function-pointer --without-manager`.
See the [incremental receipt](function-pointer-acceptance.json).

### Fixed-address ABS32 data and function pointers

The same native linker resolves `R_AARCH64_ABS32` and `R_RISCV_32` in
four-byte, aligned, zero-initialized named RO/RW cells. It writes the
unsigned 32-bit virtual address in the fixed-address ELF image and checks
representability. These may reference local and cross-object RO/RW/BSS
data, or named and fixed ABI functions (zero function addend). The
architecture remains 64-bit; the consumer explicitly zero-extends these
four-byte addresses. Invalid widths, overlapping relocations, nonzero
placeholders, wrong symbol kinds, invalid extents and stale locks fail.

Run `verify-absolute32.py` with `QEMU_BIN_DIR`; the public SDK fixture is
`verify-target-objects.py QEMU_DIR --absolute32 --without-manager`.
See [incremental acceptance](absolute32-acceptance.json).

### AArch64 page-relative data addresses

For AArch64, the fixed-address native linker also accepts an adjacent
`R_AARCH64_ADR_PREL_PG_HI21` / `R_AARCH64_ADD_ABS_LO12_NC` pair
in an exported function. Both RELA rows must be consecutive, name the
same typed data symbol and have the same nonnegative aligned in-bounds
addend. The instructions must be canonical zero-immediate ADRP/ADD
using the same X register (not X31). The pair is validated as one eight-byte
span, so a second overlapping relocation is rejected. The final 4 KiB
instruction-page displacement and low 12 address bits are both computed
from the actual image layout, independently of the 64 KiB ELF segment
alignment. Local and cross-object RO/RW/BSS data are supported, including
real loads and stores; no literal address table is needed. Unpaired,
noncanonical, or other instruction relocation families remain unsupported.

Run `verify-page-address.py` with `QEMU_BIN_DIR`, and the public native
workspace fixture `verify-target-objects.py QEMU_DIR --target arm64
--page-address --without-manager`. See [acceptance](page-address-acceptance.json).
This is target-QEMU validation, not a physical ARM board or full SDK
reconstruction.

### AArch64 scaled low-12 memory access

In addition to ADD, the adjacent low instruction may be a canonical
unsigned-immediate integer LDR/STR (32 or 64 bits) using the ADRP
destination as its base. The corresponding RELA type is
`R_AARCH64_LDST32_ABS_LO12_NC` or `R_AARCH64_LDST64_ABS_LO12_NC`.
The linker checks the exact opcode and zero immediate, natural alignment,
same symbol/addend in both rows, entire access within the named symbol,
and rejects a store into RO even through a valid external symbol.
The low address bits are scaled by access width. The acceptance fixture
actually changes and re-reads both halves of a 64-bit word, accesses a
32-bit array addend and writes cross-object BSS.

Run `verify-page-address.py --memory-address` and
`verify-target-objects.py QEMU_DIR --target arm64 --memory-address --without-manager`.
See [the incremental receipt](memory-address-acceptance.json).
Other width variants, GOT and dynamic relocation remain outside this
bounded profile. See later separated/interleaved support below.

### RISC-V64 PC-relative address pairs

RISC-V64 accepts adjacent canonical zero-immediate AUIPC/ADDI with the
same nonzero register and consecutive PCREL_HI20 / PCREL_LO12_I RELA rows.
The low relocation must refer to a zero-size local NOTYPE symbol in the
same section at the AUIPC offset, with zero addend; the high relocation
names the actual data symbol and its allowed in-bounds aligned addend.
The linker computes the signed PC-relative displacement, rounds the high
20 bits to account for the signed low 12 bits, and writes both immediate
fields. This original adjacent profile used one checked eight-byte span. Relaxation,
GOT and TLS are not included; see the later interleaved profile below.

Run `verify-page-address.py --target riscv64` with `QEMU_BIN_DIR`, and
`verify-target-objects.py QEMU_DIR --target riscv64 --page-address
--without-manager`. See [the RISC-V64 incremental receipt](riscv-page-address-acceptance.json).


### Composite provider objects (CMR1)

The native trio entry accepts a provider payload that contains multiple
independent ELF relocatable objects. CMR1 is a four-byte magic, a little
endian u32 member count (at least 2), followed by ordered u32 byte lengths and
member bytes. No trailing bytes are allowed. The first member defines the
fixed `provider` ABI entry; remaining members define named functions or data and
may use named data and import other members' symbols or the standard
library entry, or carry GNU/BSD archives after the required provider ELF.
Selected app, standard, explicit provider-side ELF and extracted archive
members now occupy a dynamically allocated vector, independent of the
workspace discovery/CMS1 producer role cap. The provider CBL3 record hashes the
entire composite payload, including member boundaries and order. The former 64 KiB aggregate quota is removed; the subsequent [wide-object change](../armrv-wide-object/README.md) also removes the individual 64 KiB and derived 917,568-byte quotas. The [CMR1 container change](../armrv-cmr1-containers/README.md) removes the obsolete 14-member packet limit for archive containers; the U32 aggregate/member lengths and exact boundaries remain. The [selected-vector change](../armrv-selected-vector/README.md) removes the separate fixed 16 selected-object quota. This
does not independently attest each member's package provenance.
The existing code/RO/RW/NOBITS layout and relative relocation constraints
apply to each object. Additional members may contain named code or solely data. A data-only
member must export at least one named, typed object in every nonempty
RO, RW or BSS pool; it need not artificially reference itself. It can
reference other objects through initialized-data PREL32, but cannot define
ABI entry functions or have unconsumed imports. Existing ABI and code-member
checks remain in place. This is not an archive extractor or a general-purpose
unrestricted linker; weak/COMDAT/dynamic objects are not supported.

`verify-provider-bundle.py` exercises 4, 5, 6, 7, 8, 9, 12, 16 and 17 objects, member reordering,
named calls, mixed RO/RW/BSS, invalid count/length/member roles, missing
and duplicate exports, and stale records. `build-provider-bundle.sh --replay`
regenerates the stored three-member provider packet using the Cao compiler.
`verify-target-objects.py --provider-bundle` exercises the actual native
workspace entry, source emission, CBL3 lock, library update, and replay.


The data-only regression splits the provider's executable helpers from
constants and state. One data-only object exports a read-only array and a
PREL32 pointer into a separately defined writable object; a second supplies
that writable object and BSS. The application reads the independently
linked array, the standard library writes BSS, and the helper follows the
cross-object data pointer. The result advances from 89 to 90 when only
the writable initializer is upgraded. Reordered members, an old lock,
missing/duplicate data symbols and unnamed pools are exercised.

### RISC-V64 adjacent PC-relative memory access

For a canonical AUIPC with a nonzero destination, the adjacent low
instruction can also be LW, LWU, LD (PCREL_LO12_I), or SW and SD
(PCREL_LO12_S), with the AUIPC base and a zero initial immediate. Only
the checked local AUIPC label may be used for the low relocation.
The linker encodes signed I or split S immediates, checks natural
alignment and full access within the named data symbol, and rejects
stores into RO. The fixture reads both halves of 64-bit local/external
data, updates both halves of RW data, writes BSS and reads a nonzero
array addend. Other widths, RELAX, GOT/TLS, PIE, arbitrary pairs and
other relocations are outside this profile.

Run `verify-page-address.py --target riscv64 --memory-address` with
`QEMU_BIN_DIR`, and `verify-target-objects.py QEMU_DIR --target riscv64
--memory-address --without-manager`. See [incremental QEMU acceptance](riscv-memory-address-acceptance.json).

### RISC-V64 separated and interleaved relocation pairs

The relocation section is now normalized before linking. Each low I/S
record identifies its exact local AUIPC label, regardless of the order
of RELA rows. The low site may be later and nonadjacent within the same
named function. Interleaved pairs reserve only their two instruction
slots; any overlap, unmatched or duplicate high/low, malformed label,
incorrect base/opcode or nonzero placeholder is rejected. The same
bounds, alignment and RO write checks apply. That stage was one low per high (extended below), not general arbitrary
instruction sequences, RELAX or GOT/TLS. See the subsequent ARM64 extension below.

Run `verify-interleaved-address.py` with `QEMU_BIN_DIR` and
`verify-target-objects.py QEMU_DIR --target riscv64 --interleaved-address
--without-manager`. The test actually executes interleaved high/low
loads and separated loads/stores; reordered RELA records produce exactly
the same executable. See [incremental acceptance](riscv-interleaved-address-acceptance.json).

### AArch64 separated and interleaved relocation pairs

AArch64 does not have the RISC-V low-label convention. Instead, the
canonical low ADD/LDR/STR base register must match the nearest preceding
canonical ADRP in the same named function, and both RELA records must
name the exact same symbol and addend. That stage required exactly one low per high (extended below).
The full relocation section is normalized regardless of row order, and
the two instruction slots are independently checked for overlap.
Repeated use of a register for disjoint pairs is supported; unmatched,
duplicate, overlapping, wrong-register or mismatched-symbol/addend pairs
are rejected. The existing access width, bounds, natural alignment and
RO write checks apply. This is not general instruction dataflow analysis
or GOT/TLS, arbitrary relocation or PIE.

Run `verify-interleaved-address.py --target arm64` with `QEMU_BIN_DIR`
and `verify-target-objects.py QEMU_DIR --target arm64 --interleaved-address
--without-manager`. See [incremental acceptance](arm64-interleaved-address-acceptance.json).

### ARM64 and RISC-V64 shared high relocation

One validated high instruction can now supply multiple canonical low ADD/ADDI and integer load/store instructions in the same named function. ARM64 consumers match the nearest preceding ADRP base and exactly the same symbol/addend; RISC-V64 consumers identify the same local AUIPC label. ADD/ADDI may write a destination different from the base. An earlier relocated consumer that overwrites the shared base, duplicate sites, unmatched high/low, malformed opcodes or nonzero immediates are rejected. Each low retains its own width, alignment, and RO/RW access check; only repeated claims on the identical validated high are permitted. RELA row order is immaterial. This is not general instruction dataflow validation and does not support arbitrary different-addend page sharing, GOT, TLS, RELAX or PIE.

Run `verify-shared-high.py --target arm64/riscv64` with `QEMU_BIN_DIR`; public SDK test `verify-target-objects.py QEMU_DIR --target TARGET --shared-high --without-manager`. See [incremental QEMU acceptance](shared-high-acceptance.json).

### Narrow integer data address pairs

The static linker now supports 1- and 2-byte named data sections/symbols, canonical AArch64 LDST8/16 with signed/unsigned loads and byte/halfword stores, and RISC-V LB/LBU/LH/LHU/SB/SH PCREL pairs. Shared, interleaved high instructions retain independent per-consumer access extent, natural alignment and permission checks. A byte access may use an odd in-symbol addend; halfword accesses require even final addresses. Prior 4-byte address and data-entry rules remain bounded; narrowing the symbol may not cause unsigned extent underflow. This is not arbitrary dataflow, dynamic GOT, TLS, instruction relaxation or PIE. Run `verify-narrow-address.py --target arm64/riscv64` with QEMU_BIN_DIR and `verify-target-objects.py QEMU_DIR --target TARGET --narrow-address --without-manager`. See [incremental acceptance](narrow-address-acceptance.json).

### Static GOT address relaxation

In the fixed-address native ELF profile, an adjacent canonical same-register ADRP/LDR (AArch64 ADR_GOT_PAGE/LD64_GOT_LO12_NC) or AUIPC/LD (RISC-V GOT_HI20/PCREL_LO12_I) pair targeting a uniquely resolved strong symbol is rewritten to ADD/ADDI address formation. This handles data and function pointers in the same or different locked objects, including fixed ABI imports, without a runtime GOT or dynamic loader. Zero addend, one consumer and exact instruction shape are required; missing symbols, type conflicts, weak imports and mispaired records fail closed. The following actual memory access is application code, not a linker-enforced memory sandbox. This is not general GOT, instruction relaxation, PIE or DSO support. Run `verify-got-address.py --target arm64` or `--target riscv64` with QEMU_BIN_DIR; the fixtures are rebuilt with CAO_PAGE_ADDRESS and CAO_GOT_ADDRESS. See [acceptance](got-address-acceptance.json).


### Optional weak absolute pointers

Typed undefined weak symbols can initialize ABS32/64 pointer cells with zero
addends. Selected definitions supply the address; missing definitions supply
zero. The guarded indirect calls and data accesses in the weak-pointer fixture
exercise both cases. Weak imports do not cause archive extraction on their own.
See [workspace verification](../workspace-replay/README-target.md#optional-weak-pointers)
and [acceptance](optional-weak-acceptance.json).


### Global SHN_ABS constants

The native linker resolves strong default-visible, zero-size global NOTYPE
absolute ELF symbols as literal values, including constant-only objects and
archive members selected by an unresolved strong reference. Same-object and
cross-object ABS32/64 relocations in named initialized data cells apply a
nonnegative representable U32 addend, with width and overflow checks. ABS32 in writable
data and ABS64 in read-only data are exercised by executable applications.
Typed pointer imports, calls and address-formation instructions cannot resolve
to these constants; missing, duplicate, malformed and out-of-range definitions
fail closed. See [acceptance](shn-abs-acceptance.json) and the
[managed test](../workspace-replay/README-target.md#global-absolute-constants).

### ELF COMMON storage

The fixed-address ARM64/RISC-V64 native linker coalesces default-visible
global OBJECT SHN_COMMON declarations (positive U32 size, power-of-two
alignment 1–64). Selected declarations share one zero-initialized writable
extent with maximum size and maximum alignment. Explicit strong writable
storage prevails when it meets both requirements; COMMON prevails over weak.
The selected archive policy does not extract a member solely to replace an
already-defined COMMON. Missing symbols, conflicting kinds, duplicate
strong definitions, insufficient storage or alignment and malformed
declarations are refused. Typed references use the same allocation across
code PREL32, canonical address pairs and initialized ABS64 cells. The
profile retains the existing object, symbol and relocation bounds.

Run `verify-common.py QEMU_DIR --target arm64 --receipt out.json` (or
`riscv64`); add `--sdk SDK_DIR` to exercise source-package upgrade and
exact old-lock replay. See [acceptance](common-acceptance.json).
The tentative definition fixture is compiled with Clang 19 `-fcommon
-ffreestanding -fno-stack-protector -fno-unwind-tables
-fno-asynchronous-unwind-tables -Os`; the variants use the COMMON_STRONG,
COMMON_WEAK, COMMON_READONLY, COMMON_FUNCTION and COMMON_WORDS macros.
The program fixtures use CAO_COMMON, optionally CAO_COMMON_EXTERNAL.

### Historical 48-slot named/relocation capacity

The following fixed bounds are historical; see the [dynamic tables](../armrv-dynamic-tables/README.md) for the current implementation.

Each ARM64/RV64 object has a 48-slot bound for additional function, data,
absolute symbol and named import tables and each normalized relocation
category (with a 96-row aggregate export bound and up to 96 raw code
relocation rows per original section for paired relocations). The import
coverage bitmap is 64-bit, so references above slot 31 are independently
tracked. Fixed ABI roles remained, with the then-current 16 selected-object bound (since removed). The historical 4096-byte merged code/data pool and 65536-byte individual object/member boundaries are superseded by the [dynamic pool change](../armrv-dynamic-pools/README.md) and the wide-object change, respectively.
The historical source boundary is superseded by the wide raw CBL3 change.

The independent fixtures execute 48 distinct cross-object named calls and
48 initialized ABS64 data pointer relocations. The earlier linker rejected a 49th slot;
unused imports at indices above 31, missing/duplicate definitions, stale
object bytes and malformed locks refuse output. The workspace tests build
from declared Cao object sources, upgrade the last symbol from result 1 to
2, and replay the prior lock byte-for-byte.

`python3 verification/armrv-trio/verify-wide.py QEMU_BIN_DIR --target arm64
--baseline PRIOR --sdk-pair NATIVE_DUAL/arm64 --receipt receipt.json`
also runs on riscv64. The matching native SDK source reconstruction creates
both G1 and G2. See [wide acceptance](wide-capacity-acceptance.json) and
[SDK acceptance](../workspace-replay/armrv-wide-sdk-acceptance.json).

### AArch64 single-instruction address relocation

The ARM64 linker also accepts `R_AARCH64_ADR_PREL_LO21` for a canonical
ADR instruction with an initially zero immediate and writable destination
register. It resolves same-object and cross-object functions, the two ABI
entry points, and named read-only, writable and zero-filled data. Function
addresses require a zero addend; named data addresses accept byte offsets
strictly within the symbol. The signed 21-bit displacement is encoded
directly, independently of the paired ADRP/LO12 profile. Relocation sites
must be in a declared function and must not overlap other sites.

`verify-adr-address.py QEMU_BIN_DIR` exercises indirect calls in both
directions, local and external data, an unaligned byte address, stale locks,
malformed instructions and out-of-bounds offsets. The matching SDK's
`verify-target-objects.py --target arm64 --adr-address` verifies fresh
package resolution, upgrade and old-lock replay. The existing RISC-V64
linker image is unchanged.

### RISC-V64 compressed fixed-image relocations

The RV64 LP64 static linker accepts `EF_RISCV_RVC` on otherwise supported
soft-float ELF objects, permitting two-byte instruction/symbol alignment and
canonical `R_RISCV_RVC_BRANCH` (C.BEQZ/C.BNEZ) and `R_RISCV_RVC_JUMP`
(C.J) relocation slots. Each slot is written as exactly 16 bits; signed
displacements must be even and fit the instruction (branch −256 to 254,
jump −2048 to 2046). Existing 32-bit instruction relocations can occupy
halfword-aligned sites within RVC objects. Fixed-address data relocations
retain their previous alignment and permission rules. The output flag is
the OR of selected input objects, not of unselected archive members.
Non-RVC objects and existing ARM64 behavior are preserved; other nonzero
RV ELF flags, noncanonical immediate fields, malformed records and
out-of-range relocations are rejected. This does not implement general
RISC-V relaxation, floating-point ABI conversion, TLS, PIE or dynamic linking.

Run `python3 verification/armrv-trio/verify-rvc.py QEMU_DIR --receipt RECEIPT`
(optionally pass `--old-link` for the baseline refusal comparison). The
direct test independently decodes relocated immediates and executes mixed
objects and archive selection under matching QEMU-user with an empty PATH.

### AArch64 SIMD/FP scaled memory addressing

The fixed-image ARM64 linker accepts canonical zero-immediate unsigned-offset
LDR/STR for SIMD/FP B, H, S, D and Q registers using ADRP with matching
LDST8/16/32/64/128_ABS_LO12_NC pair (including relocation 299, scale 16).
It also accepts signed-word LDRSW with LDST32. The actual access width
determines extent and natural alignment checks; stores, including STR Q,
may not target a read-only pool. SIMD destinations with the same numerical
index as a high GPR do not clobber that GPR, so shared high consumers remain
legal. Paired relocation table ordering does not affect the linked image.
This does not implement arbitrary SIMD instructions or infer arbitrary
register dataflow, dynamic linking, or PIE.

Developer regeneration uses CAO_SIMD_ADDRESS fixtures and packed Cao
object emitters. Independent ELF byte decoding and matching-QEMU execution:
`python3 verification/armrv-trio/verify-simd-address.py QEMU_DIR --receipt RECEIPT`.
Actual workspace upgrade and replay:
`python3 verification/workspace-replay/verify-target-objects.py --target arm64 --simd-address --without-manager QEMU_DIR`.

[SIMD acceptance receipt](simd-address-acceptance.json): two complete target-native
SDK generations with eleven byte-identical products each, the three fixture
objects from both generations, 28 application checks and 92 decoded relocated
slots per release/G1/G2, 22 malformed/stale and four previous-linker refusals
per generation. All 48 existing direct profiles, 30 G2 managed profiles and
four supplemental managed profiles passed; integer and linalg regression
covers 7,187 numerical comparisons. Matching QEMU is not physical ARM hardware.

### RISC-V64 RELAX companions (fixed image)

The native RV64 linker accepts canonical `R_RISCV_RELAX` (51) metadata
immediately following its matching CALL/CALL_PLT, GOT_HI20, or
PCREL_HI20/LO12_I/LO12_S relocation, at the same offset with zero symbol
and zero addend. It applies the independently validated primary relocation
with its original width and does not delete instructions or adjust code
layout. Repeated/orphaned hints, wrong fields or unsupported primaries,
duplicate real slots, and `R_RISCV_ALIGN` are rejected; the tables now use
verified ELF row counts rather than fixed per-section or per-category caps. Data relocations do not accept RELAX. AArch64 behavior is unchanged.

The real Clang 19 fixture uses `CAO_MEMORY_ADDRESS`, `CAO_LONG_CALL`, and
`CAO_RELAX_HINTS` in the three existing assembly sources. It covers both
low relocation forms and the full AUIPC/JALR call. The direct acceptance
compares the exact output ELF with the same objects after stripping hints,
validates static GOT companions separately, and rejects malformed hints
even with independently recomputed object locks. The public SDK constructs
fresh locks, upgrades the provider, and replays the old dependency lock.
See [acceptance](relax-hints-acceptance.json).

```sh
python3 verification/armrv-trio/verify-relax-hints.py QEMU_DIR
python3 verification/workspace-replay/verify-target-objects.py QEMU_DIR --target riscv64 --relax-hints --without-manager
python3 verification/workspace-replay/verify-rvc-sdk-incremental.py QEMU_DIR SDK_PAIR --profile relax-hints --helpers-only
python3 verification/armrv-trio/verify-relax-hints-sdk.py QEMU_DIR --sdk SDK_PAIR/g2 --receipt receipt.json
```

This is not actual instruction relaxation, ALIGN padding removal, hard-float
ABI conversion, arbitrary ELF, PIE, TLS, or dynamic linking.

### ARM64 single-instruction PC-relative literal loads

The fixed-address static ELF linker accepts canonical `R_AARCH64_LD_PREL_LO19`
(273) for LDR W/X/S/D/Q and LDRSW X. The immediate field must be initially
zero; the relocation must be within a named function and resolve to named
data (local or imported RO/RW/BSS). It checks the symbol extent, nonnegative
aligned addend, final natural alignment and signed 19-bit word displacement
before writing only bits 23:5. Function targets, PRFM, reserved encodings,
integer zero registers, duplicate sites, nonzero immediates and stale lock
records remain refused. This profile deliberately does not generalize to
arbitrary section-symbol pools, dynamic linking or instruction relaxation.

`verify-literal-address.py QEMU_DIR --receipt RECEIPT` executes all six
instruction classes, independently decodes the PC-relative target from
each output instruction, checks shuffled relocation order and validates
the original, upgraded and old lock images.
`verify-literal-address-sdk.py QEMU_DIR --sdk REBUILT_SDK --receipt RECEIPT`
tests the public native SDK fresh/upgrade/locked/replay path. The broader
`verify-target-objects.py --target arm64 --literal-address --without-manager QEMU_DIR`
profile checks the same fixtures and invalid workspace inputs. See
[literal-load acceptance](literal-address-acceptance.json).

### RV64 F/D floating-point memory relocations

The fixed-image RV64 static linker validates canonical AUIPC paired with
FLW/FLD (PCREL_LO12_I) or FSW/FSD (PCREL_LO12_S), alongside integer
consumers. A previously relocated FP register with the same register number
as the AUIPC integer base does not clobber that base. Every consumer must
fit its named RO/RW/BSS object, use natural final alignment, and retain
permission checks; FP stores cannot target RO memory. The low instruction
immediate is encoded using the actual I or S layout. Nonzero initial
immediates, wrong register or relocation class, unsupported widths and
out-of-bounds resolved accesses are rejected. This is a static
relocation extension, not floating-point argument ABI support, general
instruction dataflow validation, or an ISA capability detector.

The developer fixtures use `-march=rv64imafd -mabi=lp64` and the same
integer ABI as existing SDK objects. Run
`verify-fp-address.py QEMU_DIR --receipt FILE`,
`verify-target-objects.py QEMU_DIR --target riscv64 --fp-address --without-manager`
or the compact `verify-fp-address-sdk.py QEMU_DIR --sdk REBUILT_G2 --receipt FILE`.
See [acceptance](fp-address-acceptance.json). Runtime evidence is matching
QEMU-user, not physical board testing.

CBL3 原始源码动态容量与管理构建证据见[宽源锁验收](../armrv-wide-cbl3/README.md)。旧锁格式不变；源码、ABI 和 ELF 的各自表示边界仍有效。
