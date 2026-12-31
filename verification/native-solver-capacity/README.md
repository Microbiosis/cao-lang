# CDP2 native solver dynamic capacity

The previous CDP1 used one u16 slot set, one u32 global choice mask and
a fixed 32 × 16 matrix. CDP2 replaces these with a group-indexed sparse
constraint frame and allocation sized from actual data. It preserves
deterministic first-active-slot search, candidate preference, dependency
closure and cyclic-branch rejection. It does not delegate search to Zig:
Zig prepares version eligibility and independently validates the solver's
receipt; the native executable does constraint propagation, selection and
backtracking itself.

The freestanding solver has three architecture-specific Cao byte emitters
(reconstructed with the matching Cao compiler or native emitter tool).
The shared reference C file and its development generator are not called
by the runtime or SDK rebuild. There is no interpreter, C bridge, or
native host compiler dependency in the solver's execution. See
[CDP2 protocol](../workspace-solver/README.md) for exact fields,
result codes and migration. The original CDP2 release retained a 100,000-step guard. The later
[indexed search upgrade](../cdp2-search-capacity/README.md) replaces it
with a genuine alternate-candidate budget; u32 index space and actual
allocation limits remain. Default Zig resolver's separate guards
also remain; the independent native workspace SDK's own graph limits are
not part of this change.

## Reproduce

- Rebuild the matching source emitter and solver for Linux x64, ARM64 and
  RISC-V64. The development reference generator
  `verification/workspace-solver/build-reference.sh ZIG OUT` creates
  deterministic architecture-specific emitter source. For normal SDK
  rebuild, use the matching Cao compiler and run its emitted program
  or the existing native `cao-sdk-rebuild --emit-native`; no C toolchain
  is needed at that stage. Cross-build the four Zig manager targets.
- `verification/workspace-solver/verify.py SOLVER [QEMU [X64_SOLVER]]`
  compares against independent exhaustive search, exact receipt and
  invalid frames. Pass `--legacy-reference CDP1_X64` on x64 to compare all
  bounded deterministic choices with the previous release. It also tests
  4,096 slots, 4,097 candidates, deep cycles, reconvergent dependencies,
  rollback and the preserved budget.
- `verification/native-solver-capacity/verify.py WORK TARGET RECEIPT`
  creates an actual 1,024-selected package registry with 1,088 eligible
  candidates (65 for one owner). The highest candidate creates a cycle;
  the native solver must select the next lower version. Exercise the full
  native workspace profile, including the native registry, CDP2, CDG3,
  CDL2 and comparator/compose. Pass `--legacy CDP1_X64` on x64 to test old
  protocol refusal. `--wide-owner` checks 1,024 eligible versions for one
  name with the selected global index beyond 255.
- `verification/native-solver-capacity/verify-receipt.py WORK RECEIPT`
  tests deliberately malformed or semantically invalid native replies
  through the manager. A correct external receipt must match the genuine
  solver lock; wrong ownership, missing roots/requirements, wrong versions,
  extra unreachable packages, cycles, and incorrect receipt length/tag
  must never publish a lock.
- WORK has `managers/caolib-TARGET`, `rebuilt/solve-TARGET`,
  the matching native workspace profile under `profile/native-workspace`,
  and QEMU when needed under `qemu/usr/bin`. The fixture is synthesized
  from scratch; use a fresh output directory for repetitions.

This does not change CAO-DEPS-LOCK 1 or the ordinary source workspace
build entry. It intentionally upgrades the private native solver wire
format, so CDP1 helpers must be rebuilt. Windows manager is available
as a cross-build, but its native solver entry remains Linux-only.

## Verified results

All three Linux targets used source-reconstructed final CDP2 binaries and
the full native workspace configuration, selecting 1,024 actual packages
from 1,088 eligible registry records. All produced the same 157,923-byte
canonical disk lock, complete check/build and an executable printing 1.
The highest candidate was cyclic and backtracked. x64 also actually
selected the lowest permitted version of a single owner with 1,024
eligible versions (1,025 registry records overall, selected index 1,024).
Forced cyclic high version, legacy CDP1 helper, stale lock and ten invalid
or inconsistent successful-looking receipts were refused.

Every target passed 400 exhaustive small-case oracle inputs (218
satisfiable, 182 unsatisfiable), 115 explicit invalid frames and 300
random mutations (298 invalid, two valid). x64 also compared the bounded
cases' exact choices/statuses with the previous CDP1 solver. All three
passed 4,096 slots, 4,097 candidates (maximum selected index 4,096),
a 1,024-node/4,071-edge reconvergent graph, deep cyclic rollback and
the 100,000-step budget rejection. Ordinary/strict source profiles,
exact prerelease/build labels, wrong target/helper and old lock refusal
passed on all Linux targets. Default mixed-library ABI applications
with 1,024 selected packages still print 4406ffff on x64 and 2a00 on
ARM/RV; these are regression tests of the default object-bound route,
not a claim that CDP2 supports those special object routes.

Final ARM/RV payloads have 64 KiB-congruent LOAD segments and no dynamic
section/interpreter. The same-architecture Cao compiler and cross-built
Cao emitter produce byte-identical native executables, also reproduced
by the matching native SDK emitter. The nine-tool SDK emission suite
passes on each ARM/RV target. QEMU-user used 4 KiB host pages, so neither
a physical device nor a physical 64 KiB-page kernel has been tested.
The Windows manager was reproducibly cross-built and is byte-identical
to the preceding release; the Windows PE build regression passed, not
Windows OS runtime execution. The native CDP2 solver is Linux-only.

A single representative x64 cyclic-budget-exhaustion workload with
16 slots/32 candidates (seven process launch trials, concurrent QEMU)
used 2,154 bytes/21.756 ms median for CDP1 versus 308 bytes/11.861 ms
for CDP2. This is a measured workload, not a universal speed guarantee.

The x64 native workspace coordinator rebuilt two generations under an
empty PATH: all 24 final tools were byte-identical across generations,
including the compiler and the new solver. The G2 native profile with
that G2 solver and registry tool authored fresh locked applications and
ran the version-fallback, strict effect, stale-lock, malformed registry
and actual executable regressions.
Full machine evidence is recorded in [results.json](results.json).
