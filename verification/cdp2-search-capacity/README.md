# CDP2 indexed native search capacity

CDP2's old 100,000 total-search-iteration ceiling could reject a
deterministic feasible dependency closure. It also scanned every slot
at each search step. The independent native solver now maintains a
minimum tree of active unassigned slots and an exact count of invalid
active slots, updating affected leaves when requirements or selections
change. Point updates cost O(log n); the same first-active-unassigned
slot and candidate preference are preserved. Independent Kahn cycle
detection, required-use reachability, exact input validation and host
receipt validation remain.

The first eligible candidate in a decision frame does not use a retry.
A second or later eligible candidate in that frame uses one retry;
the 513th alternative fails with exit 3 and no receipt. Blocked
candidates, deterministic descent and unwind do not consume the budget.
This bounds genuine alternative exploration rather than successful
graph size. Address-space, allocation and u32 field limits remain;
the solver still examines dependency constraints and checks entire
selected closures. The CDP2 wire format and disk lock format are
unchanged. The optional solver is Linux-only; neither the Zig default
solver nor the independent native range route is changed here.

## Reproduction

Build development references via
`verification/workspace-solver/build-reference.sh ZIG OUT`. Reconstruct
the complete matching Cao emitter for each architecture, then execute
it to reproduce the binary with an empty PATH. For x64, rebuild the
compiler twice from Cao source; for ARM64/RV64, rebuild the matching
native source decoder twice and reproduce the solver with both
generations under QEMU-user. The reference generator is not invoked
by the SDK rebuild.

```sh
python verification/cdp2-search-capacity/verify.py SOLVER RECEIPT [--runner QEMU] [--old OLD_X64_SOLVER]
python verification/workspace-solver/verify.py SOLVER [QEMU [X64_SOLVER]] --receipt RECEIPT
python verification/cdp2-search-capacity/timing.py OLD_X64_SOLVER NEW_X64_SOLVER RECEIPT
python verification/native-solver-capacity/verify.py WORK TARGET RECEIPT [--count 12002]
python verification/native-solver-capacity/verify-receipt.py WORK RECEIPT
```

Previous reference comparison uses the actual prior Cao emitter, not
a guessed implementation. Direct fixtures check 100,001 slots in a
chain and a wide root set, deep cyclic rollback and alternate retry
boundaries; all three direct solver executables emit identical results.
The old x64 binary rejects the 100,001-slot chain with exit 3 after
10.5478 s; the source-rebuilt replacement returns all 100,001 indices
in 0.0174 s (400,005 receipt bytes). The same accepted 4,096-slot input
has identical bytes with medians 20.129 ms before and 1.177 ms after,
seven host process launches under shared load. Process peak RSS was
11,904 KiB for both, with host launcher baseline included; this does
not establish a solver memory reduction or universal speedup.

## Integration evidence

The actual optional native profile (registry, CDP2, CDG3, CDL2,
comparison and compose) selected 12,002 packages from 12,066 registry
rows on x64, producing the same 1,860,539-byte lock as the independent
default manager. The highest version formed a cycle and the next
candidate succeeded. Lock, check and build took 56.039, 72.134 and
66.363 seconds respectively under shared load; the application prints
1. The forced cyclic version and tampered lock were rejected without
output. x64, ARM64 and RV64 also selected 1,024 packages from 1,088
records, produced identical 157,923-byte locks and ran the applications.
This is a real filesystem package fixture, separate from the much
larger protocol-only graph.

Each of the three source-rebuilt solvers passed 400 exhaustive oracle
cases (218 satisfiable, 182 unsatisfiable), 115 invalid frames and
300 mutations. The x64 cases were compared exactly to the preceding
source-rebuilt solver; the target cases were compared to the new x64
solver. All three accepted 511 and 512 eligible retries and refused
513 with no partial receipt. Ten forged successful-looking receipts
were rejected by the independent host validator. The ordinary native
profile regressions exercise strict effects, tagged versions, native
registry errors, stale locks and actual executable output. Separate
1,024-package default object-bound mixed-library regression outputs
4406ffff on x64 and 2a00 on ARM64/RV64.

The x64 Cao compiler was rebuilt twice with identical output; both
compiled emitters independently recreated the reference solver.
ARM/RV matching native source-decoder generations recreated the
complete Cao source of their respective solvers byte-for-byte. The
unchanged ARM/RV compiler was cross-emitted exactly and smoke-run
under QEMU. This is not a new target-native full compiler self-build.
Four Zig managers were independently cross-built and matched the
retained distribution byte-for-byte. No physical ARM/RV or Windows
OS runtime test is claimed. See the JSON receipts beside this file.
