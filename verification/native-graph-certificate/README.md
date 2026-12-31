# CDG3 sparse native dependency-graph certificate

CDG3 replaces the fixed 48 × 48 adjacency matrix and 48-package limit in
the CDG2 graph gate. The default caolib resolver does not change its
previously accepted search order or disk lock format.

## Algorithm

The host builds a sparse reverse adjacency index and produces a proposed
leaf-removal ordering using degree counts. Let n be the number of selected
packages, p the number removed, and r(v) the rank of a package in the
proposed permutation. The manager serializes every original dependency
edge in this numbering, not a subset of the edges.

The independently rebuilt pure Cao graph executable checks the entire
certificate. Every row i < p must have every outgoing edge j < i.
Every row i ≥ p must have at least one outgoing edge j ≥ p. All targets
are in [0,n), and exactly n rows must be present. Thus the prefix is
removable in order. The suffix cannot be peeled further; any nonempty
finite suffix necessarily contains a directed cycle. Together these
conditions prove the **exact maximal residual set**, not merely a cycle
hint. The host still proposes the order and handles search/backtracking.
This is native **proof verification**, not an independent native
topological-search implementation. The trusted manager invokes the
verifier rather than silently accepting its own proposal or falling back
to DFS. A valid cyclic certificate is a rejected resolution branch, not
a successful dependency lock.

Frame CDG3: four magic bytes, big-endian u32 n and p, n rows composed of
01, zero or more (02 and a big-endian u32 target rank), 03, then A5.
A valid result is exactly 01 A7 (acyclic) or 02 A7 (cyclic); invalid
frames emit no receipt. The native verifier compares four-byte integers
and uses fixed scratch tape, independent of n and edge count. The host
uses O(n+e) sparse storage and a checked frame size of 13 + 2n + 5e
bytes. The u32 index representation and real allocation/search limits
remain. At this release the separate CDP1 native constraint solver was unchanged; the later CDP2 upgrade is documented in ../native-solver-capacity/README.md.

The core input operation maps EOF to zero so the verifier cannot
distinguish EOF from a trailing zero byte immediately after A5. A nonzero
byte immediately after A5 is rejected; the trusted manager constructs the
exact frame itself and accepts only an exact two-byte ordinary-file receipt.
No external graph frame is accepted through the manager's workspace CLI.

This protocol is intentionally incompatible with CDG2; rebuild the graph
tool from source together with caolib. CAO-DEPS-LOCK 1 and package formats
are unchanged; no migration of disk locks is necessary.

## Reproduction

Use Zig 0.17.1 and the repository bootstrap Cao for all four targets.
Build `stdlib/manager/main.zig` for x86_64-linux-musl, aarch64-linux-musl,
riscv64-linux-musl and x86_64-windows-gnu. Rebuild
`source/tools/workspace-graph-peel.cao` twice with empty PATH, once under
matching QEMU-user on ARM/RV; cross-build Win64 only. The development
generator `verification/workspace-lock/native/generate-graph.py`
deterministically reproduces its Cao source; Python is not a runtime
dependency. Use a complete native workspace profile rebuilt with the
new graph tool and the CDL2 lock writer. The executable profile on each
Linux target provides graph, versions, effects, deps-scan, lock-write,
lock-compare and compose.

- `verification/workspace-lock/verify-graph.py GRAPH MANAGER WRITER VERSION [--runner QEMU]`:
  standalone oracle, malformed, false proof and backtracking tests.
- `verification/native-graph-certificate/verify-profile.py WORK TARGET RECEIPT`:
  actual 1,024-package full native profile, exact canonical lock, check,
  executable and forced cycle. The fixture is created if absent. Place
  binaries in WORK/managers/caolib-TARGET, the complete profile in
  WORK/profile/native-workspace/linux-TARGET and QEMU-user under
  WORK/qemu/usr/bin. Use a fresh output fixture for a repeat run.
- `verification/native-graph-certificate/verify-manager.py WORK CDG2_GRAPH RECEIPT`:
  actual 1,024 selected packages with 4,071 reconvergent dependency edges;
  higher cyclic candidate backtracking, explicit old-tool refusal.
- `verification/caolib-graph-capacity/verify-bound.py` with
  `--lock-tools WORK --graph-tools WORK`: mixed-library ABI application,
  including graph-gated lock and x64 graph-gated check/build/replay.

Windows executable is cross-built, not Windows OS-validated. ARM/RV
results are under matching QEMU-user, not physical boards. Neither this
change nor these results claim the separate CDP1 constraint solver has
unbounded capacity.

## Interpretation of performance

This is a capacity and protocol-layout improvement rather than a claim
of universal acceleration. Representative same-graph x64 standalone
measurements (48 nodes, 138 edges, seven subprocess trials, concurrent
QEMU jobs) showed CDG2 2,309 bytes / median 2.044 ms versus CDG3 799 bytes /
median 11.028 ms. The native verifier's constant-space byte comparisons
can be slower on small graphs. A 4,096-node / 16,330-edge acyclic proof
uses only 89,855 frame bytes rather than a quadratic matrix. The host
search still has an independent workload guard.

## Verified results

See [machine receipts](results.json). All three Linux targets exercised
the complete native workspace configuration with 1,024 truly selected
packages: the canonical 212,300-byte lock matched, lock checking and
executable building passed, executables printed 1, and a forced real
cycle produced no lock. x64 also passed a fresh independently generated
fixture and 1,024-package/4,071-edge reconvergent graph, including
backtracking from a cyclic highest version and rejecting the old CDG2
helper. Mixed ABI applications with 1,024 packages printed 4406ffff (x64)
and 2a00 (ARM/RV); exact locked replay and negative duplicate/occupied
output tests passed. The ARM/RV bound applications used native graph and
writer during lock authoring, followed by default check/build/replay.

Each Linux target passed 135 small independent graph oracles, six sparse
graphs through 4,096 nodes/16,331 edges, 52 malformed or false proofs,
and cyclic-version fallback with actual executable output; x64 additionally
checked all 512 three-vertex graphs, four proposed cuts per seeded
permutation (2,048 proofs). The 100 independent small resolver cases
matched the previous version (34 success, 66 refusal). Four paired
manager and four paired graph-tool builds were byte-identical; ARM/RV
matching-architecture builds used QEMU-user. Ordinary/strict transitive
native profiles, wrong helper/target, stale locks and output collisions
were verified on all three Linux targets and the Win64 cross-build.
Only the package manager and its graph tool changed, not compiler or
native runtime SDK binaries.
