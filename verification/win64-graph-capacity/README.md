# Win64 native selected dependency graph and dependency-lock capacity

The standalone native resolver and integrated managed build share a
dynamic selected graph. The previous fixed 48 selected packages,
2,048 active requirements, 48 reviewed pins, 64 KiB dependency lock and
64 KiB approval-read buffers are removed. The previous fixed 512 total
candidate loads and 12,000 total search visits are replaced by a budget
of 512 failed search branches, independent of successful graph depth.
Existing CAO-REGISTRY 1, CAO-WORKSPACE 1/2 and CAO-DEPS-LOCK 1 formats are
unchanged.

* Sort and index the registry as before. A requirement carries its
  exact candidate-name group and parent slot; a group has at most one
  selected candidate. Requirement and selected-frame vectors grow
  geometrically with checked 64-bit allocation arithmetic.
* Iterate explicit decision frames rather than recursing on the native
  stack; each frame records its next candidate and requirement
  checkpoint, restoring selection and appended requirements on
  backtracking. Preserve lexical need ordering and previous version
  preference, including reviewed exact versions. A failed search leaf
  consumes budget, not each unwind of an already-failed deep branch.
* Build sparse adjacency from active requirements (parallel edges
  retained) and verify acyclicity using iterative topological traversal,
  with O(V+E) graph storage and traversal. The solver still scans active
  constraints during decisions, so its total runtime is not claimed
  linear.
* Serialize selected packages in existing lexical registry-group
  order, then workspace use rows. Grow the dependency-lock buffer
  based on actual fields and exact bytes; the integrated builder's
  U32 length remains a true representable boundary. Approval uses a
  separate retained snapshot plus exact re-read before composition,
  with reviewed-version lookup indexed by registry group. No partial
  or overwritten outputs when verification fails.

## Reproduction

```sh
python verification/win64-graph-capacity/verify.py --receipt /tmp/graph.json
python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/win64-sdk.json
```

The 1,024-package receipt verifies 3,066 active requirements and a 158,832-byte exact lock. The wide fixture creates 4,096 actually selected packages, a deep
chain with parallel edges (12,282 active requirements), and a conflicting
higher app version revealed at a late lexical node. Resolution rolls
back across thousands of decisions, selects the older valid version,
and writes a 634,992-byte exact lock. Standalone resolve/check/compose
and managed fresh/reviewed/replay produce byte-identical expected
outputs and a real COFF application exiting 29. With `--prior PATH`
the old tool agrees at 48 selected packages and 2,048 requirements
and refuses the corresponding 49/2,049 cases; the new tool accepts
both. Late cycles, missing dependencies, version conflicts, altered
approval bytes, symlinks, existing outputs and allocation failures
fail closed (31 refusals in the wide receipt). A separate 512/513 rejected-candidate test verifies the
independent search-work budget. Full SDK verification reruns the
wide fixture using freshly twice-source-rebuilt G2 tools.

Linux Win64 ABI fixture only, not a Windows OS run. Workspace input
and use count (64 KiB/128 rows), path components and OS resource
ceilings, and COFF/ABI object limits remain independent. The lock
format is unchanged; managed build length is U32.
