# Linux ARM64 and RISC-V64 native workspace SDK

**Current entry:** `cao-workspace-sdk` supports bounded native source builds and locked static multi-object builds; independently selected pure-data packages are supported. See [current platform status](../../docs/STATUS.md) and the latest multi-package sections below. Earlier replay-only sections retain the historical subsystem scope.

This is the same bounded source-fragment replay as the Linux x86-64
prototype, now also an executable for each Linux target. It consumes format
1 and 2 dependency locks, validates the workspace and ordered fragment
snapshots, and builds a target executable from those snapshots. The native
replay step does not require caolib, Zig, a C compiler, an assembler, or an
external linker. It still depends on the existing target `cao sha256`
integrity helper and bootstrap compiler. Fresh exact numeric locks are
supported; range resolution is not yet wired directly into this command.
This is not general ELF-object linking or an end-to-end SDK self-rebuild.

Use absolute paths for tools, inputs and the new output:

```sh
cao-workspace-replay --locked /sdk/linux-arm64/cao /registry /workspace /approved.lock /new-plan
cao-workspace-replay /sdk/bootstrap/linux-arm64/cao /sdk/linux-arm64/cao /new-plan/build.csp /new-plan /new-app
```

For Linux RISC-V64 use the matching tools. In QEMU user mode prepend
`--runner /absolute/qemu-aarch64` (or `qemu-riscv64`) to the helper arguments,
in addition to starting the helper with the same QEMU. This is an explicit
test runner, never autodetected; the helper executable and each supplied
tool must come from a trusted SDK location. A mismatched helper ELF and a
mismatched generated executable are refused. Outputs are staged privately
and never overwrite existing destinations. This is build integrity,
not a sandbox for untrusted executables.

`rebuild-target.py QEMU_BIN_DIR OUTPUT` rebuilds the distributed emitter
streams with the corresponding bootstrapped Cao compiler, under empty PATH.
Its test runner uses short independent source segments so constrained QEMU
machines can rebuild them. Each emitted segment and final executable must
match the distribution. `verify-target.py QEMU_BIN_DIR CAOLIB_X64 --rebuilt
OUTPUT` compares the target locks/plans against an independent caolib oracle
and runs the outputs in QEMU. caolib is used only as a comparison oracle and
to create the registry fixture, not by the target replay or exact author.

The instruction-level development reference is shared with x86-64 in
`source/runtime/linux-x64-workspace-replay.reference.c`. The target replay
executables are Cao byte emitters derived from it. Re-emission is not a
claim that this reference or the full SDK was rewritten in a higher-level
Cao dialect, nor that physical ARM/RISC-V hardware was tested.

## One command on the target

`cao-workspace-build` now supports three explicit modes on both targets.
Each publishes a new directory containing `cao.resolved`, `plan/`, and
`app`, or leaves the destination untouched. The driver never launches
the generated application itself.

```text
cao-workspace-build --locked REPLAY COMPILER INTEGRITY REGISTRY WORKSPACE APPROVED_LOCK NEW_RESULT
cao-workspace-build --exact REPLAY COMPILER INTEGRITY REGISTRY WORKSPACE NEW_RESULT
cao-workspace-build --range REPLAY COMPILER INTEGRITY REGISTRY WORKSPACE RANGE_RESOLVER NEW_RESULT
```

Pass absolute paths. All tool arguments refer to the same Linux target.
`COMPILER` is the bootstrap `cao`; `INTEGRITY` is the release `cao`.
`REPLAY` and `RANGE_RESOLVER` are the matching experimental
`cao-workspace-replay` and `cao-workspace-range`. The optional absolute
`--runner` precedes the mode, as above, for QEMU only. Both driver and
range resolver pass it to their children and keep PATH empty.

The range command uses the bounded source-fragment SemVer resolver, not
the separate manager CDP2 entry point. It supports untagged `^` and `~`
bases and tagged exact identities, validates effects, and can backtrack
when a higher version has an unsatisfiable dependency. There is no caolib
fallback. The ordinary package manager and ELF object/DSO workspace
builds have not been replaced by this command.

The regression uses `verify-target-build.py CUMULATIVE_BUNDLE QEMU_BIN_DIR`.
To rebuild the native emitters first, run `rebuild-target.py QEMU_BIN_DIR
OUTPUT --tool build` and again with `--tool range`, then pass
`--rebuilt OUTPUT` to the regression. The older section's standalone
replay command alone still cannot author ranges.

## Approved static ELF object bundles

```text
cao-workspace-build --objects REPLAY COMPILER INTEGRITY REGISTRY WORKSPACE APPROVED_LOCK TRIO_LINKER APP_CBL3 STDLIB_CBL3 PROVIDER_CBL3 NEW_RESULT
cao-workspace-build --objects-author REPLAY COMPILER INTEGRITY REGISTRY WORKSPACE APPROVED_LOCK TRIO_LINKER ABI_CONTRACT NEW_RESULT
```

This optional mode uses the existing ARM64/RISC-V64 three-object linker
(`cao-prel-link-trio`) and approved CBL3 records. It demands three distinct
ordered workspace entries: application, standard library, third-party
provider. Each entry is a pinned Cao object-emitter fragment. The driver
replays the actual dependency lock, compiles and runs each authenticated
emitter using the target Cao compiler, and compares its source and emitted
ELF bytes against the approved CBL3 record. The existing linker checks
the record hashes, ABI, symbols and supported relocations. New CBL3 locks
are not authored implicitly. This mode rejects format 2 workspaces:
emitter declarations do not constrain the effects of emitted ELF code.

The driver publishes the same lock/plan/app bundle without replacing any
existing destination. App execution is separate. This is the bounded
static three-role profile, not arbitrary objects or dynamic libraries.
Only use trusted workspace emitters, locks and SDK executables; lock
checks do not sandbox the programs. QEMU uses the same explicit runner
option and runs both emitter executables and the target linker.
`verify-target-objects.py QEMU_BIN_DIR` compares with the approved caolib
trio route and checks stale locks, wrong architecture/roles, and scope.

Use `--objects-author` to explicitly approve generating fresh CBL3 records
from the workspace locked by `APPROVED_LOCK` and the supplied canonical ABI
contract. The driver snapshots the ABI, compiles the pinned emitters, and asks
the target linker to author records from the actual emitted ELF. The same
linker consumes those records on the same run. The output directory additionally
contains `app.cbl3`, `stdlib.cbl3`, and `provider.cbl3`; pass those to
`--objects` to replay without reauthoring. Missing/wrong contracts, stale
dependency locks, format-2 workspaces, and an occupied output are hard failures.
This mode does not regenerate or approve the workspace dependency lock.

## First locked object build

```text
cao-workspace-build --objects-fresh REPLAY COMPILER INTEGRITY REGISTRY WORKSPACE RANGE_RESOLVER TRIO_LINKER ABI_CONTRACT NEW_RESULT
```

This explicit entry resolves a format-1 workspace against its registry, then
authors and consumes all three object locks in the same native build. It
publishes the new dependency lock, three CBL3 records, plan and executable
as one directory. It does not change an older lock or overwrite an existing
result. Use `--objects` to replay those locks without re-resolving pinned
versions. `verify-target-objects.py QEMU_BIN_DIR --fresh-only` checks initial
resolution, a ranged provider upgrade, replay, and refusal paths.

## Isolated acceptance on a matching Linux host

On Linux AArch64 or RISC-V64, run:
```sh
python3 verification/workspace-replay/verify-target-objects.py --host-native
```

The harness stages only the six matching SDK tools and starts the driver
directly with empty PATH. Neither QEMU nor caolib is invoked. It checks the
first build, ranged provider upgrade, approved-lock replay and refusals.
The separate x86-64 parity run against caolib remains available as
`verify-target-objects.py QEMU_BIN_DIR --fresh-only`. On an x86-64 host,
`verify-target-objects.py QEMU_BIN_DIR --without-manager` runs the isolated
checks under QEMU instead; it is not a native-hardware acceptance result.

## Reconstructed static workspace toolchain

The two target directories provide `cao-workspace-integrity`, a standalone
file-digest tool for the workspace pipeline. It accepts only
`sha256 /absolute/regular/file` and returns one lowercase digest and newline.
It does not require the legacy release `cao` driver for hashing and is not a
replacement for the driver's other commands.

To exercise the static workspace path with reconstructed components, use
`GEN/arm64/g2-cao` and `GEN/riscv64/g2-cao` from the matching compiler
source replay. This builds five components per architecture and stages
only those components and the supplied generation compiler for the build:

```sh
python3 verification/workspace-replay/rebuild-target.py QEMU_DIR OUT --suite --compiler-set GEN
python3 verification/workspace-replay/verify-target-integrity.py QEMU_DIR --rebuilt OUT
python3 verification/workspace-replay/verify-target-objects.py QEMU_DIR --rebuilt OUT --compiler-set GEN
```

The output check covers first lock, library linking, a provider update and
approved replay. The test harness runs outside the SDK; the workspace
command does not call it. The component sources are Cao byte emitters;
this is not a rebuild of every SDK feature or native physical-host acceptance.

## Native emitter recompilation without a splitting script

The same-architecture `cao-sdk-rebuild` takes a previous Cao compiler,
a canonical byte-emitter source, and a new executable path:

```text
cao-sdk-rebuild /sdk/cao /source/linux-arm64-workspace-build.cao /new/cao-workspace-build
```

The executable reads the complete source, splits at output boundaries,
preserves the byte accumulator, compiles and runs each segment, compares
the bytes against the emitter instructions, and publishes only an ELF image
for the matching architecture. It refuses to overwrite an existing output. In addition to the slower independent
compile-and-run path, `cao-sdk-rebuild --emit-native SOURCE NEW_EXECUTABLE`
evaluates the same bounded byte-emitter tokens directly. It validates the
target ELF and uses the same no-overwrite publication. It does not accept
general Cao source or replace the compiler.
It uses no interpreter, split script, C compiler, Zig, assembler, or system
linker during the rebuild. For QEMU tests, prepend the target emulator to
the command and insert `--runner /absolute/qemu-aarch64` (or riscv64)
before the compiler argument. Use trusted helper, runner, and source inputs.

This is limited to the token subset used by the SDK's byte emitters, not
an arbitrary Cao program splitter. The distributed coordinator was initially
bootstrapped from the development reference. Its own emitter can subsequently
reproduce it. The maintainer test `verify-native-rebuild.py QEMU_DIR G2 OUTPUT`
only orchestrates independent tests: it does not parse or split the source.
It checks the coordinator and the five static-workspace tools against the
known distribution on each architecture. This is not yet reconstruction of
all shipped SDK components or physical hardware acceptance.

## Short command for an isolated SDK

Put these matching-architecture binaries in one trusted directory:
`compiler` (the Cao compiler), `cao-workspace-build`,
`cao-workspace-replay`, `cao-workspace-integrity`,
`cao-workspace-range`, and `cao-prel-link-trio`.
Then run a single executable:

```text
cao-workspace-sdk --fresh SDK REGISTRY WORKSPACE ABI NEW_RESULT
cao-workspace-sdk --replay SDK REGISTRY WORKSPACE APPROVED_RESULT NEW_RESULT
cao-workspace-sdk --source SDK REGISTRY WORKSPACE NEW_RESULT
```

All path arguments are absolute. `--fresh` resolves dependencies and
generates the three object locks and application. `--replay` consumes
the dependency and object locks from an approved result directory instead
of regenerating them. `--source` resolves and builds ordinary source
fragments and does not require the trio linker. The underlying driver owns
lock checks and atomic publication; the short entry never falls back to
another SDK, PATH lookup, shell, external linker, or C bridge.
The same optional `--runner` prefix applies when testing under QEMU.

The integration regression is `verify-target-objects.py ... --rebuilt OUT
--compiler-set G2 --sdk-entry ENTRY_DIR`, where the last directory has the
source-rebuilt `cao-workspace-sdk-TARGET` executables. This short command
does not expand which relocations, platforms, or effect modes are supported.

## Rebuild the static workspace SDK from one command

```text
cao-workspace-sdk --rebuild PREVIOUS_SDK REPOSITORY NEW_SDK
```

Use absolute paths. PREVIOUS_SDK must contain the matching Cao `compiler`
and `cao-sdk-rebuild`. The launcher first compiles `source/compiler.cao`
and then reconstructs ten tools from their Cao emitter sources using the
previous generation's two executables. The previous rebuilder must support
`--emit-native`, so reconstructing the byte emitters does not start and wait
for a compiler process for every chunk. The ten reconstructed tools include both rebuilding commands,
the registry parser and the dependency solver. The next directory becomes
visible only after all files succeed. It cannot replace an existing output.
No PATH tool or development compiler is called during this reconstruction.
The test shim can prepend the matching emulator using `--runner`.

`verify-native-sdk-suite.py QEMU_DIR NEW_OUTPUT` runs both generations,
compares all eleven products per architecture, then tests three-object locked
builds with the rebuilt suite. This is the static workspace subset, not
a claim that caolib, every SDK feature, or physical devices are covered.

## Resolve now, build from reviewed locks later

```text
cao-workspace-sdk --resolve SDK REGISTRY WORKSPACE NEW_APPROVAL
cao-workspace-sdk --build-locked SDK REGISTRY WORKSPACE APPROVAL ABI NEW_RESULT
cao-workspace-sdk --source-locked SDK REGISTRY WORKSPACE APPROVAL NEW_RESULT
```

`--resolve` creates `cao.resolved` and its checked source snapshot plan without
a compiler, build driver or linker. Review that dependency lock before use.
The two locked build modes read `APPROVAL/cao.resolved` and validate the pinned
package versions and bytes against the current workspace and registry. They
don't use the range resolver or trust the saved plan. `--build-locked` writes
new object locks and a static executable; it does not approve those locks in
place of the caller. Use `--replay` when the object locks are already approved
too. All outputs are new directories; neither mode rewrites the approved lock.

## Native package authoring and one-command local workspace build

The shared package implementation is compiled for the matching AArch64 or
RV64 target. Its byte emitter is included in the native workspace SDK rebuild.
The short target entry exposes:

```text
cao-workspace-sdk --pack SDK PACKAGE_ROOT INDEX NEW_MANIFEST
cao-workspace-sdk --install SDK PACKAGE_ROOT NEW_DIRECTORY APPROVED_MANIFEST_SHA APPROVED_DEPS_SHA_OR_DASH
cao-workspace-sdk --registry SDK NEW_REGISTRY ROOT MANIFEST_SHA DEPS_SHA_OR_DASH [...]
cao-workspace-sdk --registry-build SDK WORKSPACE NEW_RESULT ROOT MANIFEST_SHA DEPS_SHA_OR_DASH [...]
```

An optional `--runner /absolute/qemu-TARGET` precedes the command in matching
QEMU. The implementation forwards it only to matching-architecture native
children. All product commands use an empty PATH, no shell, development
compiler or caolib. The same pinned input checks, bounds and atomic
publication apply as for the Linux x86-64 package flow. Source-workspace
builds are supported here; ELF three-role linking remains the separate
locked target entry. Use the result's registry, workspace and build directory
with `--source-locked` to replay the exact snapshot. Tests:
`python3 verification/workspace-replay/verify-target-native-package.py QEMU_DIR`.
The optional rebuilt suite directory supplies both generations instead of
the release compiler and matching target tools. Pass `--bound` to also create
three package manifests and the registry natively, then compile, lock and link
real app/stdlib/third-party ELF objects through the target ABI and verify replay.
The same package reference is maintained in
`source/runtime/linux-x64-package-pack.reference.c`; its Linux syscalls and
child execution select ARM64/RISC-V64 behavior at build time.

The direct package tool keeps one argument contract across Linux x86-64,
ARM64 and RISC-V64: `cao-package-pack SDK ROOT INDEX NEW_MANIFEST`,
`cao-package-pack --install SDK SOURCE DEST MANIFEST_SHA DEPS_SHA_OR_DASH`,
`cao-package-pack --registry SDK DEST ROOT M D [...]`, and
`cao-package-pack --registry-build SDK WORKSPACE DEST ROOT M D [...]`.
Only the matching QEMU test uses the optional `--runner` prefix. The target
SDK's short commands are convenience entrances to the same package tool.

## Matching Linux host acceptance (ARM64 or RISC-V64)

On a matching Linux host, use the same two-generation acceptance without QEMU
or a child runner:

```text
python3 verification/workspace-replay/verify-native-sdk-suite.py --host-native NEW_OUTPUT
```

The verifier selects only the host ISA and rejects x86-64, a contradictory
`--target` or a simultaneously supplied QEMU directory before creating
NEW_OUTPUT. It removes the original seed before G2, checks all eleven
artifacts against both generations and their released bytes, and exercises
the rebuilt G2 public SDK entry with ordinary and multi-data-section objects,
native package authoring, upgrade and locked replay. The multi-data fixture
runs 99 -> 101; the native registry fixture runs 2 -> 3 and its bound
standard-library plus third-party program returns 65. All product child
processes receive PATH=/nonexistent. The Python harness is only test
orchestration; it is not an SDK dependency.

The existing QEMU command still accepts both architectures; pass
`--target arm64` or `--target riscv64` to isolate one. A successful full run
creates NEW_OUTPUT/receipt.json with mode, host ISA/kernel, and SHA-256 of
all G1/G2 tools. A failure does not write a successful receipt. Direct
execution on a matching host establishes that the harness does not launch
QEMU; it does not itself establish that the host is physical hardware
rather than a VM or another externally emulated environment.

To check just the package flow directly on a matching Linux host:

```text
python3 verification/workspace-replay/verify-target-native-package.py --host-native --bound
```

This remains a bounded static three-role ELF SDK, not a general linker or
a complete self-hosted caolib. Keep physical-board provenance separate from
the matching-host receipt.

The full suite also checks the provider multi-code-section fixture
(`--multi-text`), including separately aligned internal helper calls,
fresh locks, upgrade/replay and rejection. The receipt includes
`multi_text_upgrade_and_replay` only after this test passes.

The full native SDK suite now additionally runs the all-role multi-code
fixture (`--all-multi-text`), where the app, standard library and provider
each carry two aligned executable sections and an internal function
relocation. Its receipt records `all_multi_text_upgrade_and_replay` after
fresh build, upgrade and locked replay have passed.

The SDK suite now also runs the additional named cross-object fixture
(`--cross-symbol`), including fresh package resolution, native object
authoring, real link and upgrade/replay, and a locally valid package
whose missing external definition is rejected without a build output.
The receipt records `cross_symbol_upgrade_and_replay` when this has passed.

### Native automatic multi-package provider linking (ARM64/RISC-V64)

A format-1 workspace can select **distinct package/fragment pairs** (at least three in the bound object profile) with `use` rows:
application first, standard library second, provider entry third, then
additional provider code or data-only fragments. Multiple named fragments
from the same package share its version pin but each has an independent
source hash and object in the ordered plan. Repeating an identical
package/fragment pair is rejected. The existing native resolver chooses
package versions and the replay tool independently verifies every package,
dependency and source hash. The native workspace builder compiles each
selected fragment independently, creates the ordered CMR1 provider object
bundle in a private on-disk spool, and emits its CBL3 lock, without a hand-built composite
source or external packer. CMS1 in the provider's source field contains
magic, member count, and each source length plus 64 lowercase SHA-256
hex bytes from the verified source plan; the CBL3 payload hashes the
whole source ledger, ABI and CMR1 bytes. The workspace lock separately
pins package identity, version, entry and source hash. Replay recomputes
both ledger and object packet and compares all bytes with the approved
record. The ordinary three-fragment single-provider path retains its raw
source and object record format.

For example, an application depends on standard and provider; provider
depends on helper1, which depends on helper2. Its ordered uses are
`app, stdlib, provider, helper1, helper2`. The same `cao-workspace-sdk
--fresh` / `--replay` / `--build-locked` entry emits and links the packet.
The test `verify-managed-provider.py` builds five distinct versioned
packages, upgrades just helper2, replays the new lock, and rebuilds the
old one. It intentionally rejects modified packets, missing exports,
duplicate selection and altered use order. The selected use order is
explicit; unrestricted ELF and automatic archive extraction are not yet
provided. The former aggregate object-packet limit is superseded by the wide CMR1 change below. The historical 64 KiB source
fragment limit is superseded by the raw and bundled CBL3 source changes below.


### Native manager: independently locked data-only packages

The same explicit ordered `use` workflow accepts provider packages that
export only typed RO/RW/BSS data, including PREL32 data-to-data references
across packages. Seven independently locked packages (app, standard
library, provider entry, two executable helpers, constants, and state)
are compiled separately, combined by the existing native manager, and
linked with their CMS1/CBL3 provenance intact. The data-only package
requires no dummy code or synthetic copy of another package.
`verify-managed-provider.py --data-only` upgrades only the state package
(89 → 90), checks exact object and source ledger, replays the approved
lock, rebuilds the older lock, and rejects changed order, missing symbols,
duplicate selection and corrupted objects. Physical ARM/RISC-V hardware
and automatic discovery of object dependencies are outside this result.

### Native manager: multiple independent objects from one package

`verify-managed-provider.py --data-only --multi-fragment` combines
six independently versioned packages containing seven explicitly selected
object fragments. One package exposes two distinct emitter fragments;
the dependency resolver pins that package only once while the plan and
provider ledger bind both fragment hashes and emitted object bytes in
order. ARM64 and RISC-V64 QEMU runs return 89, then 90 after updating
only the state package. Replay is byte-identical and the old lock still
returns 89. Duplicating or reordering either fragment is refused without
publishing a result. The three ABI roles and explicit use selection remain; the historical 3–16 object count has since been removed. This profile is not automatic archive extraction
or unrestricted ELF linking.

### Historical native manager: expanded object bound (16)

At that stage the shared bound covered app, standard library and up to 14 provider
members, selected as distinct package/fragment pairs. The former CMR1 aggregate 64 KiB quota is superseded by the wide CMR1 change; the later wide-object change removes the individual 64 KiB limit. `verify-managed-provider.py --large-chain`
uses 16 independently versioned packages. The provider invokes thirteen
separate named helpers. ARM64 and RISC-V64 QEMU runs return 35; changing
only the last helper returns 36, replay is byte-identical, and the old
lock rebuild still returns 35. Corruption, missing exports, duplicates
and changed order are refused. The lower-level linker additionally
rejected an actual 17-object packet before publication; the later selected-vector and role-vector changes supersede these limits. This did not
introduce automatic dependency discovery or unrestricted ELF.


## Declared object discovery (ARM64/RISC-V64)

An opt-in `CAO-OBJECT-WORKSPACE	1` header declares an object workspace.
The original three-explicit-row mode uses `use` rows for the app, standard library and
primary provider. The native range resolver selects the package graph as
usual, reads the verified manifest snapshots of the selected packages,
and appends all `file	fragment	obj-*` declarations (except the explicit
pairs) sorted by package name then fragment name. No filesystem glob,
unreachable candidate or ordinary non-object fragment is selected. The
existing 16-object/64-KiB CMR1 bounds apply. The locked replay checks
that each declared object row, its digest and its position exactly match
the pinned package manifests; it does not solve versions again. The locked object profile additionally verifies the graph: exact versions including build metadata, caret and tilde ranges, all root and transitive requirements, reachability of every pin, and absence of cycles. The approved old pin is retained even if a newer eligible registry entry exists.
Source-only build rejects this distinct profile. The actual ABI roles
remain as before; it is not a general arbitrary-object linker.

`verify-declared-objects.py QEMU_BIN_DIR --suite SDK_GENERATIONS --target arm64`
(and `riscv64`) builds the six reachable package/seven object data fixture,
upgrades one leaf, replays exact and old locks, and rejects missing,
reordered, duplicated or modified object rows, a fourth explicit use,
source-only calls, a stale fragment and the 17-object boundary.
A host-native mode is provided for future physical Linux acceptance.

`verify-locked-object-graph.py` exercises 14 pinned-graph mutation refusals (including valid manifest hashes for unrelated or wrong-version packages) and confirms byte-identical replay of the old valid graph after a newer eligible release appears.

The current scoped [declared object acceptance](declared-object-acceptance.json) records complete native G1/G2 rebuild hashes (11 products per architecture), execution on byte-identical SDK products and the matching-QEMU metadata/explicit-build regressions. It does not represent physical hardware or a fresh run of every other older fixture.

The [pinned graph acceptance](pinned-object-graph-acceptance.json) records incremental native dual-generation reconstruction of the three changed tools per architecture, 14 direct mutation refusals plus two through the public author route, and real fresh/upgrade/old/replay/ordinary explicit-object applications. The prior complete two-generation catalogue supplies unchanged products; this update does not claim another fresh compiler rebuild.


### Ordinary source lock replay

Both ordinary workspace formats now apply the same pinned dependency graph
validation as the declaration-driven object profile. The replay tool verifies
the workspace use order and each requested fragment's identity and digest
against its hashed package manifest, not just a self-consistent lock and
file pair. It refuses absent and unrelated dependencies, incompatible
versions, cycles, undeclared uses, reordered uses and rewritten fragments
not declared by the pinned manifest. The approved old pin remains unchanged
after newer eligible registry entries arrive. Format 2 retains declared-effect
budget checks. The original 48-package and 2,048-requirement bounds have been replaced by sparse dynamically allocated graph storage and an explicit traversal stack (see the later [capacity acceptance](../standalone-native-graph/README.md)).

Run `verify-source-lock-graph.py` with the native SDK (x86-64) or matching
QEMU engine (ARM64/RISC-V64). The [acceptance receipt](source-lock-graph-acceptance.json)
records a fresh complete 24-product x86-64 workspace SDK pair and incremental
native dual-generation regeneration for ARM64/RISC-V64. It distinguishes
ordinary source tests from object-workspace regression.
No physical ARM/RISC-V hardware is claimed.

### Native registry capacity

[Actual-size native registry inputs](../armrv-registry-capacity/README.md)
remove the 128-candidate and 64 KiB registry limits from ARM64/RISC-V64
workspace resolution, exact authoring and reviewed replay. The accepted
1,024-row registry (85,828 bytes) contains actual installed provider
versions; fresh range selection uses the highest eligible final entry.
At this historical stage the 48-package graph, 2,048 requirements, independent manager registry scanner, package authoring and x86-64 registry limits remained. The later standalone graph capacity release removes the graph, requirement, and x86-64 replay registry quotas; package authoring/install/registration remain separate paths.

### Single explicit application, automatically classified objects

The same `CAO-OBJECT-WORKSPACE\t1` header now accepts one explicit app `use` on ARM64/RISC-V64. All other members are independently declared `obj-*` fragments in reachable pinned packages. The native linker classifies each compiled ELF using the identical role parser used for record authorization, requiring exactly one standard ABI entry and one provider entry. Extras remain in canonical package/fragment order; the manager caches each compiled member once, derives the actual linking order, then writes the existing CBL3/CMS1/CMR1 records and verifies them on replay. The dependency lock still records canonical discovery order, not ABI ordering. Missing or duplicated ABI roles fail closed. Three-explicit mode remains a valid same-format workspace. The historical maximum of 16 roles was removed by [dynamic workspace role vectors](../armrv-workspace-role-vector/README.md). The private three-digit plan naming and per-package declarations remain independent constraints; the historical 48-package graph quota is subsequently removed. The former 64 KiB dependency-lock byte quota was removed by [actual-size dependency locks](../armrv-dependency-lock/README.md); the locked verifier and approved-lock snapshot now check actual input bytes and exact EOF without a grammar-derived package-count quota. Fixed ABI and payload bounds remain.

Run `verify-declared-objects.py QEMU_DIR --suite SDK --target arm64 --auto-roles` (repeat for riscv64) for upgrade, replay, old lock and refusal checks; `verify-managed-provider.py QEMU_DIR --suite SDK --large-chain --auto-large-smoke` verifies a 16-object workload.

The native locked SDK also tests initialized-data ABS64 (AArch64) / R_RISCV_64
(RISC-V) pointers via `verify-target-objects.py ... --absolute-data`, with local
RW and cross-object RO/BSS pointers. The image is fixed-address ET_EXEC, not
PIE or a dynamic object. See [the incremental receipt](../armrv-trio/absolute-data-acceptance.json).

The `--function-pointer` fixture extends ABS64 to local and cross-object named functions and fixed ABI function entries in a static ET_EXEC image, including two independent objects using the same standard-library address. See [incremental acceptance](../armrv-trio/function-pointer-acceptance.json).

### Fresh cumulative ARM64/RISC-V64 replay (2026-12-25)

Each target's previous native generation reconstructed the Compiler and ten
SDK tools from the current sources, then G1 reconstructed G2 under matching
QEMU-user with an empty PATH. All 11 files per target are identical between
generations and the distribution. Occupied output and incomplete source
were refused. The rebuilt tools then passed native package/install/registry
and bound standard-library/provider execution (65), source upgrade (2→3),
single-application automatic role discovery (89→90→89), and the interleaved
address workload (78→79), with lock, role, symbol and output refusal checks.
See [focused fresh replay receipt](fresh-armrv-rebuild-2026-12-25.json).
This is a fresh SDK rebuild and selected public regressions, not a rerun of
every historical fixture, unrestricted ELF linking or physical hardware.

The ARM64/RISC-V64 public workspace suite additionally exercises `--shared-high`: one high instruction with multiple low ADD/ADDI and load/store consumers, using native lock creation, upgrade and old-lock replay. See [shared-high acceptance](../armrv-trio/shared-high-acceptance.json); QEMU is not physical hardware.

The public native workspace suite adds `--narrow-address` for ARM64 and RISC-V64 signed/unsigned 8/16-bit loads and stores, narrow named sections and symbols, shared high relocation, byte-internal addends, dependency upgrade and old-lock replay. See [narrow address acceptance](../armrv-trio/narrow-address-acceptance.json). QEMU results are not physical hardware tests.

The public native workspace suite adds `--byte-pointer`: the application emitter combines local and cross-object ADRP/ADD or AUIPC/ADDI byte addresses with initialized ABS64 pointers, preserving narrow signed loads and shared-high memory relocation. Named data offsets must be strictly within the symbol; actual access width, pointer-cell alignment and PREL32 rules remain checked. See [byte-pointer acceptance](../armrv-trio/byte-pointer-acceptance.json); QEMU only.

The public native workspace suite adds `--got-address`: locked application/stdlib/provider emitters contain canonical static GOT address pairs, indirect calls and RO/RW/BSS data references. The SDK authors the native ELF and dependency/object locks, upgrades a provider, and rebuilds the old lock. See [GOT relaxation acceptance](../armrv-trio/got-address-acceptance.json); QEMU only, no runtime GOT or DSO support.

### Native tail branches

ARM64 `R_AARCH64_JUMP26` resolves a canonical zero-immediate B to a
defined function. RISC-V64 `R_RISCV_JAL` accepts JAL x0 as well as the
normal JAL ra; non-relaxable `R_RISCV_CALL` / `R_RISCV_CALL_PLT` accept
the canonical AUIPC t1; JALR x0,t1,0 tail sequence in addition to the
ordinary ra call sequence. Relocation preserves the destination
register and therefore does not overwrite the caller's return address.
Only function targets, zero addends, proper bounds and nonoverlapping
relocation slots are admitted. Existing direct calls and static GOT
semantics remain unchanged.

The fixture crosses the fixed standard-library ABI, a local function and
a third-party/standard-library boundary. The native managed workspace
runs 52, upgrades to 53 and replays the old lock. See
[tail-branch acceptance](../armrv-trio/tail-branch-acceptance.json)
and `verify-target-objects.py QEMU_DIR --tail-branch --without-manager`.

### Conditional branches

ARM64 supports `R_AARCH64_CONDBR19` on B.cond and CBZ/CBNZ, and
`R_AARCH64_TSTBR14` on TBZ/TBNZ. RISC-V64 supports `R_RISCV_BRANCH`
on BEQ/BNE/BLT/BGE/BLTU/BGEU with 4-byte alignment. The fixed-image
linker preserves condition and register fields, encoding the signed
PC-relative displacement without changing the continuation address.
Canonical zero-immediate instructions, defined function targets, zero
addends, signed range and disjoint sites are required. No veneer,
arbitrary labels, compressed branches or relaxations are implied.

The fixture executes both a false branch to a trapped local function
and a true branch across local/ABI/independent-object boundaries.
The native SDK accepts the three locked source objects, upgrades the
provider and replays the old lock. The direct suite checks malformed
instructions and rejects valid-object layouts exceeding the ISA's
branch range (ARM64 TSTBR14 and RISC-V64 BRANCH).

Reproduce with `verify-target-objects.py QEMU_DIR --conditional-branch --without-manager`
and `verification/armrv-trio/verify-conditional-branch.py QEMU_DIR --target arm64`
(or `--target riscv64`). [Acceptance record](../armrv-trio/conditional-branch-acceptance.json).
QEMU-user execution does not constitute physical hardware acceptance.


### Native GNU/BSD ar dependency selection

The ARM64/RISC-V64 single-app object workspace can discover an independently
locked `obj-*` Cao fragment that emits a regular GNU or BSD ar archive. The primary
app, standard ABI entry and provider ABI entry remain explicit ELF objects
in the CBL3 record; the manager accepts archive bytes as supplemental CMR1
members. The target linker verifies archive framing and each member's ELF
profile, then repeatedly selects only members defining currently unresolved
strong named symbols. The real member symbol table, rather than the archive
index, determines selection. Explicit objects take precedence; archive order
breaks ties; two selected strong definitions of the same name are rejected. An unselected
member's unresolved imports do not enter the linked image.

Supported containers: regular GNU and BSD ar, short names, GNU long-name tables,
BSD inline padded extended names and optional bounded index records (including
BSD SYMDEF variants). GNU and BSD archives can be linked together. Each archive member must be a supported
same-target EXTRA object. The current native linker dynamically indexes
archive candidates and their validated export-name offsets (no fixed
64-candidate quota); native selected objects use a [dynamic vector](../armrv-selected-vector/README.md), including
the three ABI roles; automatic workspace discovery/CMS1 production uses a [dynamic role vector](../armrv-workspace-role-vector/README.md) within the independent dependency metadata and plan naming constraints. An explicitly emitted raw CMR1 may contain more
archive containers ([container acceptance](../armrv-cmr1-containers/README.md));
only selected ELF objects consume linker slots. Current source/object packet
fields are independent U32 lengths. Thin archives, arbitrary ELF relocations
and shared objects are outside this profile. See
[dynamic archive candidate index](../armrv-archive-index/README.md).

Run `python3 verification/armrv-trio/verify-archive-selection.py QEMU_DIR
--target arm64 --sdk SDK --receipt result.json` (repeat for riscv64); SDK is
the rebuilt native tool directory with `compiler`. Pass `--llvm-ar /path/to/llvm-ar` for actual BSD-format fixtures and mixed GNU/BSD
selection. The verifier produces archives with development `ar` or `llvm-ar`,
then the target SDK independently
compiles the pinned Cao emitter sources in an empty PATH. See the
[GNU acceptance receipt](../armrv-trio/archive-selection-acceptance.json)
and [BSD acceptance receipt](../armrv-trio/bsd-archive-selection-acceptance.json).


### Defined weak ELF symbols

The ARM64/RISC-V64 native static linker accepts default-visible defined weak
functions and objects in named code and data sections. Among selected objects,
a strong definition prevails; otherwise the first weak definition in the
linker's object order prevails. Conflicting function/data kinds and duplicate
strong definitions fail. Relocations to a weak definition in its own object
also use the prevailing definition, including initialized function/data pointers.
The fixed ABI entry symbols remain strong. Defined weak symbols consume a
named lookup slot (at most 16 slots per object, including ordinary imports).
An already-defined weak symbol does not itself pull an archive member.
Typed undefined weak imports are supported in the following bounded profile.

Run `python3 verification/armrv-trio/verify-defined-weak.py QEMU_DIR
--target arm64 --sdk SDK --receipt result.json` (repeat for riscv64). The
[receipt](../armrv-trio/defined-weak-acceptance.json) covers two target
linker generations, actual QEMU execution, and managed source-package upgrade
and old-lock replay.


### Optional weak pointers

Default-visible undefined weak ELF FUNCTION and OBJECT symbols may be used in
initialized ABS32 and ABS64 pointer cells with zero addends. The native linker
resolves selected definitions normally (strong before weak); when genuinely
absent it writes zero. An undefined weak reference alone does not select an
archive member. A conflicting kind, untyped weak symbol, nonzero addend, direct
instruction relocation, nonabsolute relocation or weak fixed ABI symbol is
rejected. Application code must test an optional pointer before use.

Run `python3 verification/armrv-trio/verify-optional-weak.py QEMU_DIR
--target arm64 --sdk SDK --receipt result.json` (repeat for riscv64).
The [receipt](../armrv-trio/optional-weak-acceptance.json) records guarded
indirect function and data access, archive nonextraction, direct and managed
native builds, and exact replay of the older absent-provider lock.


### Global absolute constants

The automatic ELF role classifier accepts constant-only input objects with
strong global SHN_ABS/NOTYPE exports. A source package containing such an
object participates in normal dependency resolution and lock validation.
Run `python3 verification/armrv-trio/verify-shn-abs.py QEMU_DIR --target
arm64 --sdk SDK_DIR --receipt RECEIPT` (or `--target riscv64`).
The [receipt](../armrv-trio/shn-abs-acceptance.json) records empty-PATH
target execution, ABS32/64 data values, archive selection, package upgrade,
exact old-lock rebuild and malformed/overflow refusal cases. This is a bounded
static-linking profile.

### ELF COMMON storage
Both target SDKs resolve common-only independent source packages and selected
archive members. The managed fixture builds against tentative storage, upgrades
to explicit initialized writable storage, then reconstructs the previous
locked application byte-for-byte. The app, standard library and provider
share the prevailing allocation. See [COMMON acceptance](../armrv-trio/common-acceptance.json).

### Expanded SDK replay for the integer-library 1.3 update

The [32-profile replay receipt](expanded-sdk-c6819e2-acceptance.json) records
the full ARM64/RISC-V64 target SDK suite on the exact product baseline
`c6819e2`: both source-built generations have 11 identical release products
per architecture. All listed ordinary and multi-object builds, managed
package upgrades (including a 16-package chain), exact old-lock replay,
object discovery, and source/lock graph validation completed under matching
QEMU-user with an empty tool PATH. The replay was resumed in groups, with
two RISC-V tests retried after a subprocess deadline expired. The changed
harness deadlines only accommodate slow execution; product bytes are
unchanged. This is not physical-board acceptance.

### RISC-V64 compressed object replay

The managed native SDK supports fixed-image RV64C branch/jump relocations
in soft-float ELF objects with `EF_RISCV_RVC`. The selected objects' flags
are propagated to the final executable; mixed RVC/non-RVC objects remain
linkable. The `--rvc` fixture exercises fresh project resolution, compilation
from source fragments, provider version upgrade, refusal of missing named
imports and byte-identical previous-lock replay through the native SDK.
Use `verify-target-objects.py QEMU_DIR --target riscv64 --rvc --without-manager`
or the full `verify-native-sdk-suite.py --target riscv64 QEMU_DIR OUTPUT`
for matching QEMU-user acceptance. No general RISC-V relaxation or physical
board claim is made.

The [incremental two-generation receipt](rvc-incremental-sdk-acceptance.json)
records 20 target-native helper emissions (ten helpers per generation),
byte-identical release products, and four independent fixture source
emissions per generation. The unchanged compiler bytes match both
generations of [the previous full native rebuild](armrv-wide-dual-rebuild.json);
the incremental test does not claim a fresh full compiler self-rebuild.
Run `verify-rvc-sdk-incremental.py QEMU_DIR OUTPUT` to rebuild the helpers
and test the public managed entry, or pass `--helpers-only` to verify the
helper generation independently.

### RV64 RELAX metadata

The public `--relax-hints` profile uses Clang-produced RISC-V64 ELF objects with
canonical RELAX companions on PC-relative address/load/store and CALL_PLT
primary relocations. The native SDK resolves the original fixed-width
instructions without shrinking them, creates matching locks, upgrades the
provider and replays the old lock. The standalone linker also refuses malformed
or repeated hints, including fresh forged lock records, and preserves exactly
the same ELF bytes as the no-hint form. See [linker acceptance](../armrv-trio/relax-hints-acceptance.json).
The matching target runs under QEMU; no claim of physical hardware or
general RISC-V instruction relaxation.

### RV64 F/D memory relocation

The native SDK accepts canonical soft-float ABI ELF objects containing
F/D floating-point loads and stores addressed by AUIPC and PCREL_LO12_I/S.
Both the application and the library/provider objects can refer to named
RO/RW/BSS data, including multiple consumers of one high instruction.
The `--fp-address` profile checks actual execution, exact lock authoring,
upgrade and old-lock replay; the standalone validator additionally
checks the final instruction fields and fresh malformed object locks.
See [acceptance](../armrv-trio/fp-address-acceptance.json). This is an
integer calling convention with FP instructions, not the floating-point
argument/register ABI. Verify the unchanged compiler and rebuild exact SDK helper
products from the accepted parent manifest with
`verify-rvc-sdk-incremental.py QEMU_DIR OUTPUT --profile fp-address --prior-manifest PARENT_SHA256SUMS --helpers-only`,
then use `verify-fp-address-sdk.py` on the resulting G2 directory. The
compiler core is the previously validated identical binary, not freshly
self-hosted by this incremental helper test.

### 动态源码包负载

源文件和许可证通过分块校验与私有快照签发、安装、注册和重放，不再设置 256 KiB 单片、4 MiB 合计及 128 MiB 注册表固定容量。记录数量、元数据语法、各目标编译器/对象格式、SHA-256 位长和实际 I/O 资源独立检查。QEMU-user 不是物理板卡验证。

复验：`verify-native-payload-size.py` 在匹配架构的 SDK 目录上执行；QEMU 路径使用 `--runner`，指定 `--arch arm64` 或 `--arch riscv64`。开发参考生成器 `build-payload-reference.sh` 不参与正式 SDK 重建；`verify-manager-native-dual.py` 在原生目标解码器上重建两代工作区 helper。

### Bundled emitter source lengths

A provider bundle's CMS1 source descriptor contains the exact U32 source
length and the CSP1 SHA-256 of each verified private fragment. The native
workspace builder previously copied each fragment into its 64 KiB raw
CBL3 source buffer merely to read its length. It now reads the size of
the already verified private regular-file snapshot, checks nonzero U32
representation, and keeps the unchanged source hash and emitted object
lock. This does not change the CMS1 or CBL3 formats or the then-current direct raw CBL3
source limit for unbundled objects, ABI bounds, or the aggregate CMR1 object
packet limit. The ordinary compiler's independent resource limits still apply.

```sh
python3 -B verification/workspace-replay/verify-managed-provider.py QEMU_BIN_DIR \
  --suite SDK_TWO_GENERATIONS --wide-source 65536 131073
```

### Raw CBL3 source capacity

The native workspace builder now transfers an already verified raw source
from its private snapshot in bounded chunks instead of copying the whole
file or CBL3 into fixed arrays. The consumer compares the actual bytes as
it streams the private frame, then the linker independently verifies the
SHA-256 and ELF. Each CBL3 source has a nonzero U32 length. The raw ABI and
individual ELF member and CMR1 count bounds are independent. See [wide CBL3 tests](../armrv-wide-cbl3/README.md).


### CMR1 composite capacity

The aggregate provider packet is no longer copied into a 64 KiB buffer. The native builder writes each exact private object to a CMR1 spool with its U32 length; authoring and reviewed replay stream and compare the same spool bytes. The same path accepts a wide CMR1 packet emitted by the explicitly selected third source. At that stage, the individual object/archive 64 KiB boundaries derived the aggregate maximum of 917,568 bytes. The [next wide-object generation](../armrv-wide-object/README.md) removes both fixed file budgets, uses private cached files for discovered objects, and checks U32 payload/member lengths. The historical 14 provider member quota was later separated from the selected-object cap for explicit raw CMR1; target relocation semantics and ABI constraints remain. The subsequent [dynamic-pool generation](../armrv-dynamic-pools/README.md) removes the 4 KiB text/data pool quota. See [historical wide CMR1 acceptance](../armrv-wide-cmr1/README.md).
