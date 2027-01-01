# Linux x86-64 native SDK replay verification

From the distribution root, run:

    bash verification/linux-x64-sdk-replay/verify.sh /absolute/new/result

This never overwrites an existing result directory. The first generation is
built with the distribution's boot compiler; that generation then rebuilds
the native SDK from source, including its rebuilder and split-segment linker.
Both builds use an empty effective PATH. The harness compares both generation
trees, requires their complete sorted file list and hashes to match the
release catalogue, and stages rebuilt tools to validate app, standard
library and four independently locked third-party objects on the same build.
It also checks the direct executable path with separate RX and R-- load
segments, the ordinary locked path with PC32/PC64 read-only tables,
and independently mapped writable storage and absolute relocations in the
freestanding path. Missing static weak symbol addresses in canonical 64-bit
GOT loads are folded to same-size immediate zero without changing flags;
assembled plain/relaxable forms, GCC PIC fixture and fixed ELF execution are
checked. That initial static-only acceptance did not cover dynamic weak
imports or GOT branch-to-undefined; subsequent dynamic profiles are below.
Both generations separately reproduce the single-import and bound dynamic
ELF writers. The dynamic fixture suite then uses those reconstructed tools
in the isolated SDK and runs different shared-library configurations. Earlier builds may be compared by passing two extra absolute
generation paths; that mode verifies products without recreating them.
An identical but incomplete or stale pair is rejected before loading either
generation. The replay also exercises PC64 provider references, GOT-indirect
function calls, eight versioned/data imports with sectionless DSOs, and eight independent DSOs.

GNU as is only used to prepare fixture objects, and GNU ld is only used in
the independent relocatable-output check. The packaged caolib is exercised
as a caller, not self-hosted or rebuilt here. This is a Linux x86-64
verification, not Windows, ARM64 or RISC-V64 SDK acceptance.

The reference catalogue `linux-x64-g2.sha256` records the 85 expected
products. For the shared-library discovery update, the changed bound
scheduler and bound driver were independently rebuilt from the Cao
emitters and compared byte for byte. The DSO scanner's readable C
development reference is not an input to the SDK replay. The added native archive helper and its emitter are now part of the fixed-point catalogue. `verify-native-archive.sh` selects GNU short/long names, BSD inline names and actual ELF symbols, including an archive without an index; four selected objects link to the identical runnable image as four separate objects. Wrong object locks and malformed/ambiguous archives are rejected. The static native entry also supports bounded recursive archive closure: root symbol plus exact 2/3/4 lock slots, recursively resolving strong undefined symbols, ignoring weak undefined imports for extraction, rejecting ambiguity, missing dependencies and excess members. GNU, BSD and index-free repacking preserve byte-exact linked output. The explicit recursive archive list historically supported up to eight archives separated by `|` (8 MiB total, 4096 records, 256 strong undefined references). The [static archive capacity upgrade](../linux-x64-static-archive-capacity/README.md) removes those input and explicit closure count quotas; managed automatic discovery is separate. Symbol selection now finds a unique highest-rank definition (strong > COMMON > weak), independently of member and archive order; ties at the highest rank fail, even for COMMON or weak. Explicit member-name ambiguity remains an error. This is not general GNU archive-order semantics or automatic COMMON coalescing. Unspecified archive path discovery and dynamic archive closure remain unsupported.

Run verification/linux-x64-sdk-replay/verify-catalogue-gate.sh with Bash
to test rejection of empty, stale, mismatched and non-regular generations.

## Combined static workspace + linker replay

The workspace profile and native link profile can be staged together without
using release executables for the tested commands. Rebuild each profile twice
in empty PATH (G0→G1→G2), then run:

    bash verification/linux-x64-sdk-replay/verify-workspace-closure.sh /abs/new-result /abs/link-G1 /abs/link-G2 /abs/workspace-G1 /abs/workspace-G2

Use the release `cao-sdk-rebuild` to start the linker profile and compile
`source/runtime/linux-x64-workspace-rebuild.cao` into the workspace seed as
described in the workspace lock guide. This harness checks the release link
catalogue and both generation pairs, combines only the rebuilt executables
with the static ABI metadata, and runs locked three/four-object workspaces
against their respective generation's link SDK. Both rebuilt profiles also exercise two/three/four explicit and recursively selected archive closures, native cohort author/replay with raw/selected/repacked objects, direct locked build, rejection of altered archive content and mismatched metadata, and reapproval of upgraded archives. It omits the old provider
text conversion tools. Newly reconstructed G2 also runs exact, range and
pinned source builds. No packaged manager is installed in the combined SDK;
the external oracle verifies fixture locks and expected artifacts only.
This is a static Linux/x86-64 integration check, not full manager self-host,
a Windows test, or a new dynamic linker acceptance.


The recursive archive update has its own `recursive-archive-acceptance.json`
receipt. It records an incremental dual-generation rebuild: only the three
changed source emitters and emitted tools are newly reproduced with the two
previously verified native compilers, and all unchanged products are taken
from their corresponding previously fully rebuilt generations. The complete
83/24 catalogue pair is compared and the full existing SDK replay and isolated
combined workspace replay are rerun. It is not a claim that all 107 products
were freshly recompiled in this iteration. The two earlier archive receipts
describe the historical explicit-selection baseline at commit 00351ed.


The cross-archive update is recorded in `cross-archive-acceptance.json`.
Only the native archive helper and its emitter changed; both were regenerated
from source by the preceding two native compilers using empty PATH. The
unchanged products come from the preceding verified paired catalogues.
The complete 83/24 pair is checked, including direct archive tests and the
full isolated combined workspace replay. The unchanged generic static and
dynamic paths retain the preceding recursive-archive regression evidence.


Ordinary source workspaces now validate the pinned graph and manifest use
order for both format 1 and format 2. The workspace closure harness invokes
`verify-source-lock-graph.py` against the rebuilt x86-64 SDK to reject
internally consistent but graph-invalid lock rows, and verifies old locks
and executable output after new registry versions arrive. See
[the source lock acceptance](../workspace-replay/source-lock-graph-acceptance.json).
The source-lock update independently rebuilt all 24 workspace products
G0→G1→G2 with empty PATH; the 13 products used in the native regression
are byte-identical to that full pair. This does not rebuild the unchanged
83-product linker profile again.

PIC recursive archive closure now recognizes the canonical undefined GNU
`_GLOBAL_OFFSET_TABLE_` marker only when no actual REL/RELA row refers to
it. The marker is not an archive dependency; referenced GOT-base
relocations remain refused. A weak optional GOT pointer does not pull
its otherwise unused archive member; the native raw and recursively
selected provider programs are byte-identical and execute correctly.
The workspace cohort includes the same weak GOT path with narrow PC
relocations and its source/object locks.

The count-independent native static link path additionally tests 5–8
independently locked objects via direct/recursive archive builds and
independent equivalent four-object fixture output. The direct ET_EXEC and
ET_REL eight-object outputs run against fixed-address/writable and
relocatable fixtures; a ninth object is refused. Native workspace cohort
author/replay has 21 hashes at eight objects, with real RW/BSS updates and
old-lock rejection. Dynamic entrypoints retain their old bounded arity.

The [eight-object acceptance receipt](eight-object-acceptance.json) records
the five changed tools and five emitters rebuilt in two generations,
the actual outputs and the incremental test scope. It does not claim a
fresh complete 83+24 product pair or unrestricted ELF.

The x86-64 managed source-object profile uses a single application fragment
and discovers 2–8 independently declared `obj-*` emitter fragments in the
resolved package graph. It uses the source-lock graph validator, native
compiler, ABI envelope/object lock author and existing static many-object
linker without the Zig manager. The approval binds dependency and object
cohorts; a new version requires fresh approval. No generic C-like
source-to-object compiler, dynamic linking in this declared-source profile or implicit archive
search is claimed. Run `verify-x64-managed-objects.py G1 G2 LINK_G1 LINK_G2`
through the isolated rebuilt SDK. The Python fixture assembles/encodes
input packages as test setup, not as part of the managed build.


The explicit native workspace and bound scheduler many-object routes now
also accept the existing dynamic suffix (`--shared` / `--dynamic`) after
the entry symbol. Explicit independently locked objects and explicit imports no longer
have a fixed eight-object quota. Explicit automatic DSO discovery now also
allocates object snapshots by actual arity and indexes temporary ET_REL
references; only the remaining dynamic symbols consume the eight import slots.
Declared DSO workspace cohorts also allocate actual object and archive counts, using decimal cohort arity. The private import list is delimited
and object/lock pairs can never be consumed as imports. The existing
dynamic writer still supports eight imported symbols and eight DSOs;
the OS loader resolves the shared libraries at runtime. `verification/dynamic-versioned/verify-many.sh G1 G2 LINK_G1 LINK_G2`
covers independent object counts, versioned and unversioned imports,
RW/BSS and replacement DSOs, with explicit locked workspace parity.
The dynamic suffix remains unsupported on the static approval cohort and
declared-source managed profile; it does not pin runtime DSO content.
The explicit static cohort uses decimal arity, actual-sized snapshot and
lock buffers, and exact chunked replay. See the direct-object-capacity
acceptance for the newer incremental tests.

The many-object suffix also accepts repeated `--shared-pin PATH SHA256`.
Pinned libraries are read once into private snapshots and hashed using the
native Cao SHA-256 pipeline, including its exact digest receipt, before ELF
discovery. The same snapshots serve discovery; the ET_REL inputs are
also snapshotted before discovery and locked linking. Unpinned shared
discovery uses the same snapshot path. No SONAME means the original
basename, not the staging filename. The digest does not constrain the
runtime loader. The pin regression is enabled in the workspace gate.

Bounded undefined weak dynamic GOT imports use WEAK GLOB_DAT for canonical pointer loads only; missing optional exports retain a runtime zero slot rather than becoming a compile-time zero. Pinned workspace and raw direct build, optional export appearance/removal, typed symbols and refusal cases are covered by `dynamic-versioned/verify-weak-imports.sh`. The existing static weak zero and prior DSO approval gates remain separate. Explicit version weak GOT imports additionally require an exact matching export at build time and a retained GNU version node at load time. The native lock and declared-source workspace variants verify versioned weak function/data references, exact non-default selection, stale locks, upgrades and replay. See `dynamic-versioned-weak-acceptance.json`. This is incremental acceptance; no full catalogue replay is implied.

Strong initialized RW dynamic addresses use actual R_X86_64_64 RELA
records alongside existing GLOB_DAT, with zero function addends, bounded
nonnegative object addends, checked writable
slots and up to 32 pointer references per import. The native locked
workspace and declared object/DSO source package paths both passed
incremental dual-generation acceptance, including upgrade/old replay.
See `dynamic-initialized-pointer-acceptance.json`, `dynamic-interior-pointer-acceptance.json` and
`verification/dynamic-versioned/verify-initialized-pointers.sh`.

Strong initial-exec TLS DSO imports use GOTTPOFF/TPOFF64, with discovery of the TLS template and GNU versioned symbols. See dynamic-tls-acceptance.json, verification/dynamic-versioned/verify-tls-imports.sh and the TLS variant of verify-x64-managed-dso.py.

## Fresh cumulative replay (2026-12-25)

Both profiles were freshly reconstructed G0→G1→G2 in empty PATH on native
Linux x86-64: 83 linker and 24 workspace products per generation (including
emitters and overlapping compiler products), not merely copied unchanged
products. The linker release catalogue, two additional dynamic writers,
full linker regression and combined isolated native workspace regression
all matched and passed. The combined run includes native package/install/
registry/resolve/lock/build, static 2–8 object cohorts, managed DSO source
packages and initial-exec TLS. See [the exact receipt](full-sdk-replay-2026-12-25.json).
This verifies the covered native profiles, not unrestricted ELF, complete
high-level caolib self-hosting, or cross-platform SDK closure.

The opt-in automatic dynamic COPY path accepts bounded PC32 MOV/LEA references to 4/8-byte default-visible strong writable DSO objects. A defined executable dynamic symbol and R_X86_64_COPY slot preserve executable/DSO address identity. Declared-source and pinned native workspace builds, replacement, old lock and refusal checks are covered in dynamic-copy-acceptance.json; this incremental stage does not imply a whole SDK replay or general COPY/PIE support.

The fixed-address COPY profile additionally accepts mixed canonical PC32 and GOTPCREL/REX_GOTPCRELX address loads, and initialized writable R_X86_64_64 pointers with in-object nonnegative addends. GOT loads are relaxed to LEA of the executable COPY slot, while initialized cells hold its fixed address; the host loader still performs the COPY and DSO rebinding. See dynamic-copy-mixed-acceptance.json; this is not PIE or arbitrary COPY.


### Weak function call and tail-call profile

A known weak function uses one WEAK FUNC/GLOB_DAT loader slot for both
canonical GOT address loads and direct PC32/PLT32 CALL/JMP or
GOTPCREL/GOTPCRELX control transfers. Direct-only imports also emit a
jump thunk, with no fabricated address-taking relocation. Missing optional
functions yield a null slot; the caller must guard execution. Weak
data, unknown callable types without a verified function export,
noncanonical instructions/addends are not accepted by this profile. Typed
weak initialized RW pointers with zero addends are covered by the separate
[optional pointer acceptance](dynamic-weak-initialized-acceptance.json).

`verify-weak-calls.sh` checks ordinary and explicit GNU version modes,
runtime presence and absence, canonical direct and indirect CALL/JMP,
direct-only functions, and incorrect targets. The explicit-version
managed source package (`CAO_TEST_WEAK_CALLS=1`) verifies fresh locks,
upgrade, exact old-lock replay, and raw equivalent. The combined SDK
gate also reruns the existing integer and linalg packages using the
same rebuilt G1/G2 tools. See
[acceptance](dynamic-weak-call-acceptance.json).

The current SDK includes the source-to-IR fusion tool. The official bound lowerer calls it directly; the independently callable decoder/fold tools remain for diagnostics. The fixed-point catalogue includes the pure Cao fusion executable, lowerer, and rebuilder.

The COPY profile supports 1/2-byte scalar exports in addition to 4/8 bytes, with matching byte/word MOV and MOVZX/MOVSX load encodings and bounded address-taking; see [narrow COPY acceptance](dynamic-copy-narrow-acceptance.json). The private import markers cannot be passed via the explicit public dynamic suffix.

### Explicit automatic DSO object capacity (2027-01-01)
Independent ET_REL snapshots are now allocated for their true arity. An
indexed temporary symbol-reference vector gathers candidate references,
marks internal definitions in a second pass and compacts unresolved records
in original first-use order before validating DSO exports. Eight final
dynamic symbols and eight libraries remain the separate writer limits.
The [capacity receipt](dso-explicit-object-capacity-acceptance.json) records
8/9/17/65/129 live objects, exact old eight-object output and old nine-object
rejection, pinned/unpinned direct and locked workspace outputs, plus public
caolib unpinned parity at 129 objects. Both full native SDK profiles were
source-rebuilt twice and passed cumulative gates. This earlier receipt covers only explicit discovery; the later declared-source
capacity extension has separate verification. Subsequent [explicit DSO byte capacity](../linux-x64-dso-byte-capacity/README.md) and [declared DSO source capacity](../linux-x64-declared-dso-byte-capacity/README.md) remove the fixed file-size quotas; actual ELF and system-resource constraints remain.
