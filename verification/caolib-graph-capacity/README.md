# Default caolib selected dependency graph capacity

The previous default resolver capped its selected package vector and cycle
state at 48. The existing registry may contain far more candidates than
actually selected packages, so candidate capacity alone did not fix the
dependency closure. The default manager now stores backtracking decisions
and rollback checkpoints in a growable vector, uses exact-name selected
and pinned-version indices, and locates contiguous sorted candidate ranges
by binary search. An iterative DFS over the selected dependency lists
checks cycles without a fixed bitset, adjacency matrix or process-stack
depth. Existing lexical requirement order, version preference, dependency
checks, and canonical lock sorting are preserved.

The CAO-DEPS-LOCK 1 format does not change. Lock input uses an actual
regular-file snapshot with EOF validation rather than a fixed 64 KiB
read; the default writer and vendor registry use dynamic byte vectors.
Lock identities are validated by an exact index; existing pins and content
hashes still must match. The same lock can be used offline, and outputs
remain no-overwrite. Symlink lock input is explicitly refused.

Separate limits are **not removed** by this migration: the 12,000-node
search-work guard, per-workspace/manifest/dependency row limits, and
experimental native protocol CDG2/CDL1 (48 selected packages at this release; CDL1 subsequently replaced by CDL2) and CDP1
(16 slots/32 candidates). The explicit native graph/lock helpers now
produce named errors on large graphs, rather than silently switching to
the default resolver. Independent native SDK workspace range/replay/author
paths and link/object/ABI formats retain their own limits.

## Reproduction

Build both preceding and candidate caolib from Zig 0.17.1 for the manager
targets, and run the Linux binaries in their matching execution environments.
QEMU-user is sufficient for the Linux ARM64/RISC-V64 first acceptance gate
but is not physical-board acceptance. Windows manager PE is cross-built
only; no Windows OS runtime was exercised.

    python3 verification/caolib-graph-capacity/verify.py ABS_MANAGERS ABS_PRIOR_MANAGERS ABS_QEMU graph.json --native-profile ABS_PROFILE
    python3 verification/caolib-graph-capacity/verify-bound.py ABS_MANAGERS ABS_QEMU bound.json
    python3 verification/caolib-graph-capacity/verify-small.py ABS_X64_MANAGER ABS_PRIOR_X64_MANAGER small.json --native-profile ABS_PROFILE --native-solver ABS_NATIVE_SOLVER
    python3 verification/caolib-graph-capacity/verify-guards.py ABS_X64_MANAGER guards.json
    python3 verification/caolib-graph-capacity/benchmark.py ABS_MANAGERS ABS_PRIOR_MANAGERS ABS_QEMU benchmark.json

The profile directory contains the seven same-target workspace helper
executables produced from the existing source/tools/workspace-*.cao
programs. The native solver is the existing binary reconstructed from
source/runtime/linux-x64-workspace-solve.cao. No compiler, ABI or native
helper binary changes were needed in this slice.

## Acceptance

- Real 48, 49, 128, 512, and 1,024 distinct selected source packages on
  each of x64, ARM64 and RISC-V64. At the old boundary all lock bytes
  match the predecessor; the predecessor refuses 49. At 1,024 the
  independent canonical lock is 212,300 bytes and vendor registry is
  143,375 bytes, with exact offline and replay checks, source and application
  output 1. Duplicate/missing/truncated/symlink locks, deep cycle, late
  conflicting requirement, stale dependency, occupied output and vendor
  destination, and altered pin are rejected. A wrong higher candidate's
  deep cycle backtracks to the valid lower candidate.
- Actual bound SDK calls with 1,024 selected participants: x64 lock
  207,948 bytes, the existing standard-library/third-party ABI program
  outputs 4406ffff for input 01; ARM64 and RISC-V64 lock 207,967 bytes,
  linked app/stdlib/provider outputs 42 for inputs 9 and 10. Rebuild
  with the same lock is byte-exact; duplicate and occupied output refused.
- 100 independent small-graph oracle and predecessor differential cases
  (34 accepted, 66 refused); successes have exact predecessor locks and the
  same diagnostic bytes for refusals. Native graph profile and experimental
  native solver also pass three real successful cases. All three target
  historical CDL1/CDG2 profiles pass at 48 and explicitly refuse 49. For current reproduction rebuild the CDL2 writer; the current script expects CDL2 to accept 49 while CDG2 still refuses 49.
- x64 1,024-node reconvergent DAG with 4,085 dependency declarations:
  exact graph edges, 157,823-byte lock and deep-cycle rejection. Independent
  28-candidate/14-slot combinatorial graph hits the 12,000 search-work guard,
  proving the guard remains effective even when package count is small.
- The previous wide registry gate test (1,024 candidates), >5 MiB payload
  package and x64 dual-object, native archive selection and tensor golden
  tests all pass. Four manager binaries independently built twice from the
  same source; native compiler/SDK products remain unchanged.
- Seven alternating equal 48-node lock workloads measured on each target.
  New/old latency varies by target with no universal improvement claim;
  host-observed peak RSS and individual timings are in benchmark.json.
