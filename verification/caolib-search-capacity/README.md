# Resolver capacity and speculative retries

The default Zig caolib no longer shares a 12,000-entry budget between
deterministic search descent, native graph checks and CVR3 memo keys.
Selected packages and pending declarations use growable storage; the
number of distinct native version comparisons is likewise determined by
actual input and available allocation. CVR3 still accepts at most 64
queries per frame, validates every response byte and its completion
marker, and populates the memo only after the entire response passes.

The independent combinatorial guard now allows 512 **alternate eligible
candidate selections** across the entire search. In each decision frame
the first eligible candidate is free; the second and later eligible
candidates are counted. Rejected ranges/exports, mandatory descent and
unwinding a single-choice chain are not alternate choices. The 513th
retry reports `DependencySearchLimit` and publishes no lock. A large
single-choice cycle or contradiction reports its actual cause instead of
being hidden by the old total-step counter. This is a deliberate change
to the search resource policy, not a change to version precedence,
candidate ordering, package data, or CAO-DEPS-LOCK 1.

The successful traversal still scans pending declarations; this change
is a capacity correction rather than a claim of linear-time resolution.
Physical memory, file system, input size, allocator and target format
limits remain. The standalone Linux native range solver and optional
CDP2 each still have their own work limits. The independent native
Win64 resolver has its own failed-branch policy; it is not the Zig
policy. No new compiler instructions or package formats are required.

## Acceptance

- `verify.py`: actual registry, package and dependency files, independent
  canonical lock, old manager refusal, new lock/check/build/executable,
  deep cycle/conflict refusal, then distinct CVR3 queries through the
  actual source-built native version gate and lock writer. All run with
  empty PATH.
- `verify-branch.py`: 511 and 512 alternate choices succeed, a 513th is
  rejected without output. Run on the three Linux instruction sets.
- The existing 100-case exhaustive independent oracle and differential
  lock/error test, 1,024-node reconvergent DAG and combinatorial guard,
  native version validation and 1,024-package bound SDK regression were
  retained.
- Four Zig manager executables rebuilt independently from the changed
  source and compared exactly. Compiler and native protocol tool
  sources are unchanged. Linux x64 is native; ARM64/RISC-V64 are
  QEMU-user; the Win64 manager is cross-built, not tested on Windows OS.

## Measured large input

x64, 12,002 selected packages, 24,002 dependency declarations, exact
1,824,526-byte lock. Baseline refused after 22.978 s; new manager
completed authoring in 22.427 s, independently matched the lock and
verified source composition and the actual executable (stdout 1).
Deep cycle and conflict both refused without output. A distinct
12,001-query candidate group passed native CVR3 validation and generated
the same lock as the ungated manager; baseline rejected the group.
These timings compare refusal with completion and are not evidence of
a general speedup. See the machine receipts beside this document.
