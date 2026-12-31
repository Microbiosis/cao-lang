# Win64 native workspace and use capacity

The standalone dependency resolver and integrated managed build now
retain a dynamically sized exact-EOF workspace snapshot and allocate an
ordered vector from actual use rows. The 64 KiB workspace buffer and
128 combined require/use row limit are removed. CAO-WORKSPACE 1/2,
CAO-DEPS-LOCK 1 and native provider lock formats are unchanged.

* Hash the actual workspace bytes with the shared full-width SHA-256
  path before parsing. Maintain checked 64-bit use-vector capacity,
  references into the retained snapshot, and group-index chains.
* Bind only uses belonging to the candidate under evaluation. Exact
  fragment name/kind lookups in the manifest index provide payload
  hashes and resolved effects without scanning every workspace use
  for each manifest or effect row. Rejected candidates cannot substitute
  a cached hash for a later selected candidate.
* Serialize and compose the original ordered use vector, including
  intentional repeated fragments, and recheck actual selected payloads
  during composition. Preserve dependency, effect and approval semantics,
  exact output bytes, ordinary-file checks and atomic publication.
* Remove the old fixed-size workspace read/parser rather than increasing
  its constant. The 64 KiB payload hashing chunk is not a file limit.

## Reproduction

```sh
python verification/win64-workspace-capacity/verify.py --receipt /tmp/workspace.json
python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/win64-sdk.json
```

The wide fixture has 4,096 distinct actual fragment files across two
selected packages, 4,099 ordered use rows including repetitions,
1,024 root require rows, 361,694 workspace bytes, 47,903 concatenated
source bytes and 633,631 exact dependency-lock bytes. A higher version
with incomplete fragment coverage is rejected, and the older candidate
is selected with independent expected hashes. Direct COFF author outputs
and managed fresh/reviewed/replay are byte identical, executing with
exit 29. The format-1 large case uses 16,385 rows of ordered fragment
uses, 1,409,080 workspace bytes, 192,605 composed bytes and 2,572,773
dependency-lock bytes; standalone and full managed build/review/replay
operate on the same exact source and execute with exit 29.

`--prior PATH` compares the previous executable at 128 combined
require/use rows and its refusal at 129; the new tool succeeds at both.
The wide case exceeds the old byte cap as well (individual legal row
fields are bounded, so the 128-row cap would normally be reached
earlier). Malformed trailing rows, unknown or unselected package uses,
missing fragments, denied effects, payload/lock mutations, reordered
workspace, symlinks, allocation failure and output conflicts are
rejected with no partial output; 29 refusals in the wide receipt.
Full SDK verification repeats the test using actual twice-source-rebuilt
G2 tools.

Linux Win64 ABI harness, not a Windows OS run. No fixed row/byte capacity
remains in this native resolver's workspace, registry, selected graph,
single-package metadata or dependency-lock storage. Successful managed
builds still honor U32 frame/source/lock length representation, path
and OS limits, 512 failed search branch budget and COFF/object/ABI
constraints. Separate Zig caolib workspace/plan and Linux native plan
consumers still have independent limits; this change does not alter them.
