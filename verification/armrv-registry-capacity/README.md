# Native ARM64/RISC-V64 registry resolution capacity

The native workspace fresh resolver and exact lock author previously used a
128-candidate static array and a 64 KiB input buffer, independently of
the 48 selected-package graph bound. The reviewed-lock path also read the
registry into that fixed-size buffer. The candidate and parsed-version
vectors now use the actual number of newline-terminated registry rows.
An exact-sized regular-file read checks EOF, final newline and control
characters, and validates candidate index range before allocation. The
fresh resolver uses independent hash indices for (name, version) and path
uniqueness; full byte comparisons decide duplicate identity. Selected package
path checks and lock, graph, version and output contracts remain unchanged.

Scope: native Linux ARM64/RISC-V64 workspace range/fresh resolution, exact
lock author, and reviewed lock registry input only. The 48 selected-package
graph, explicit workspace/dependency/manifest rows, separate manager
registry scanner and Zig registry path were independent at this milestone.
The latter two were addressed in a [subsequent iteration](../caolib-registry-capacity/README.md).
This change does not claim to remove every package-management limit.

The verifier creates real package directories with 1,022 provider versions,
selects the highest compatible version (last registry row), and compares
fresh vs reviewed snapshots at 128, 129 and 1,024 rows. It also exercises
actual native SDK fresh and reviewed build and execution with the 1,024-row
index, using matching QEMU and empty PATH. Candidate and path duplicates,
malformed/truncated input, selected-version duplicates on replay, symlink,
and obsolete predecessor limits are checked.

## Acceptance

- `registry.json`: both architectures, 128/129/1,024 installed candidate
  records, 85,828-byte index, exact reviewed plan; actual native fresh/replay
  linked program outputs 42 for inputs 9 and 10. Seven rejected registry cases
  per target, overflow rejected and no partial publication.
- `exact.json`: exact-authoring input 78,667 bytes with 1,024 entries;
  output 01; old and new 128-entry locks/plans byte-identical. Three interleaved
  runs are illustrative: median ARM CPU 92.342 → 83.446 ms and RV 64.309 →
  64.053 ms, identical per-target median RSS; not a universal performance claim.
- `dual-rebuild.json`: 220 independently verified source chunks, eight
  reconstructed range/replay tools from the two previously verified native
  compiler generations; all match the official decoder and distribution.
  `sdk-reuse.json` checks unchanged prior public SDK products.
- `managed.json`, graph logs, native package and linear-algebra receipts:
  fresh/reviewed 17 and 33 roles with actual outputs 36 and 52, ordinary source
  and pinned-graph validation, pack/install/registry and actual bound app65,
  1,961 numeric comparisons per target with provider upgrade and old lock.
  Matching QEMU-user with empty PATH; no new physical hardware or Windows OS
  run. Four-target compiler sources and unchanged products retain prior gates.
