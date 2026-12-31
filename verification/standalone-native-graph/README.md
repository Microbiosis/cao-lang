# Independent native workspace graph and source-emitter capacity

This is the Linux standalone workspace SDK's own exact author, range solver,
approved lock replay and native build, not the manager's CDP2/CDG3 gate.
The development references use raw Linux syscalls; the distributed/rebuilt
native tools are generated from Cao byte-emitter source. This is not a
claim that the reference algorithms are written in a higher-level Cao
dialect.

## Changes

- Read registry, workspace, dependency declarations and approved lock as
  exact regular-file snapshots, allocate by actual bytes and validate LF
  termination and exact EOF. Preserve the existing CAO-REGISTRY 1,
  CAO-DEPS 1/2, CAO-WORKSPACE 1/2 and CAO-DEPS-LOCK 1 wire formats.
- Remove fixed 48 selected packages, 2,048 accumulated requirements, x64
  128 registry records and small registry/lock/workspace/dependency-file
  quotas in the resolution/replay paths. The approved graph stores sparse
  edges and verifies reachability and cycle freedom by iterative DFS.
  Exact authoring and range resolution use an indexed selected name table,
  and range resolution uses a checked dynamic requirement vector and
  explicit backtracking frames. Keep canonical package ordering, exact
  versions, caret/tilde constraints, selected-use ordering and effect policy.
- X64 reviewed build copies the approved lock to its same private snapshot via bounded streaming chunks, with checked byte accumulation instead of the former 64 KiB byte quota. The replay performs the actual format and graph validation.
- ARM/RV object workspace: read the actual workspace and lock rather than
  assume a small metadata file, and size role lists by the real use count.
  Neither the ABI role protocol nor the private plan-name format changes.
- X64 workspace SDK reconstruction: the full replay code emitter now
  exceeds the ordinary compiler's 32,766 optimized records. The coordinator
  first source-builds a native stream helper, which reads the seven existing
  scalar delta/output Cao tokens, generates independently compilable
  8,192-byte output chunks, compiles each through the supplied real Cao
  compiler, runs it and compares all bytes with the decoded expected chunk.
  The next chunk starts from zero. It checks exact EOF, valid input tokens,
  resulting ELF machine, errors and atomic no-clobber publication. No total
  emitter byte limit is imposed by the helper. The helper is part of the
  same two-generation SDK process, not a host C compiler or an external
  linker. Other ordinary compiler constraints are not changed.
  The historical intermediate emit-workspace-replay and emit-workspace-range
  files are replaced by emit-workspace-stream and cao-workspace-stream;
  the final workspace SDK commands retain their names and arguments.

The 12,000 range solver visit/materialization work guard remains; no
unbounded search is promised. Ordinary selected fragment plans and
single-package manifest rows retain their existing separate limit of 128,
and ARM/RV private three-digit plan names and object format/ABI boundaries
still apply. Package signing, installation and one-command local registry
creation have their own independent quotas, not removed here.

## Reproduction

- Run the developer reference generators in the workspace-replay directory
  only when changing implementation references. Run the matching Cao
  compiler and workspace SDK coordinator twice without a host compiler
  in PATH. Compare all generated tools and source-built helpers.
- Run verify.py with --target x64/arm64/riscv64, --sdk pointing to the
  reconstructed workspace SDK, --qemu-bin-dir where appropriate, --count
  1024 and --output for the JSON receipt. The fixture has long package
  names, a deep reconvergent graph, a higher cyclic root version and 65
  irrelevant alternate candidates. Each exact, reviewed and fresh range
  build uses the public native workspace path. Expected canonical lock
  bytes are independently authored from exact fixture hashes.
- Run verify-stream.py against the reconstructed x64 SDK, repository root
  and a JSON output path; this checks the actual oversized emitter and
  output beyond 65,535 bytes, malformed late input, wrong architecture,
  symlink and collision refusal.
- Run the pre-existing source-lock-graph suite and the managed provider or
  managed-object suites with --graph-size 129 or, on x64, the environment
  variable CAO_TEST_GRAPH_COUNT=129. The latter execute real object-linked
  application, standard-library and third-party provider code while the
  pinned closure contains many additional non-object dependency packages.

The ARM64 and RISC-V64 execution environment is matching QEMU user mode,
not physical hardware; no Windows OS behavior is asserted by this change.

## Source-rebuild evidence scope

x86-64 reconstructs the complete workspace tool set, including the compiler and
new stream helper, in two successive generations. ARM64/RISC-V64 use the
unchanged, previously accepted native compiler executable; all ten changed or
unchanged SDK helpers are regenerated from their Cao emitter sources in two
native SDK tool-generation passes (the smoke coordinator also compiles a
small real Cao program). The actual source and ABI application tests run
with that unchanged native compiler. The compiler program itself is not
claimed to have been rebuilt twice again on ARM/RV in this incremental cut.

The independent verify-compiled-blocks.py accepts --cross-compiler pointing
to the source-built x64 G1 Cao compiler and --block-size 8192. All changed
ARM/RV native tool images are compiled in 19 source blocks, and each emitted
block runs on the matching QEMU ISA; the concatenated bytes are checked
against both the released binary and the native two-generation tool profile.
The separate --prefix-only --block-size 800 mode compiles and runs the first
block of each changed image using its matching-architecture compiler (six
blocks); this is deliberately labelled a prefix check, not an additional full
matching-compiler reconstruction.

## Acceptance record

[Machine-readable acceptance results](results.json) include exact artifact
hashes, both SDK generation ledgers, actual source and ABI workloads,
old-lock/invalid-graph checks, native package workflow regressions and the
streamed image boundary test. The common 1,024-package graph has 1,090
registry rows and 4,083 requirements; all three targets produce the same
213,159-byte canonical range lock and execute output 2. The x64
4,096-package closure uses 16,371 requirements and an 852,135-byte lock,
and the workspace and single dependency file both exceed 300 KiB. It
actually executes the reviewed/exact/range builds and rejects five
malformed or inconsistent locks, including the valid-hash deep cycle.
The native x64 managed object profile executes eight real objects with
513 pinned packages; both ARM/RV profiles execute five actual fragments
with 129 pinned packages, including upgrade and old-lock replay. These
package counts are not the number of linked object files.

The x64 stream helper reproduces the actual 18,624-byte replay ELF from
856,134 source bytes, where ordinary single compilation is refused.
It also verifies an exact 65,537-byte padded ELF emission and ten
failure/non-overwrite tests. Timings are observed concurrent cloud
execution times, not a controlled speed claim.
