# Win64 native registry candidate capacity

The standalone native resolver and the integrated managed workspace builder
share a dynamically sized, exact-EOF snapshot of `cao.registry`. The
previous 64 KiB registry-byte and 128-candidate limits are removed. The
`CAO-REGISTRY 1` and dependency-lock disk formats are unchanged.

* Count actual validated rows and allocate a stable candidate vector, with
  checked 64-bit allocation arithmetic. Candidate strings point into the
  retained registry snapshot; no pins exist yet while sorting it.
* Sort candidates in place by path to reject exact duplicate paths, then
  by name, descending numeric core version and ascending exact version
  string to reject identity duplicates and preserve the prior tie rule.
  Both sorts have bounded O(N log N) comparisons and do not depend on a
  collision-prone hash table.
* Binary-search the requested name, scanning its candidates in the
  original priority order. Reviewed versions, exact matches, compatible
  ranges, prerelease handling and failed-candidate backtracking remain
  unchanged. No registry-wide scan repeats for every fallback.
* Reject invalid ASCII, incomplete rows, invalid fields, unsafe path
  components, reparse points and allocation failure. All rows are
  validated before any candidate is selected; an unselected malformed
  record is not silently ignored. Locked outputs remain atomic.

## Reproduction

```sh
python verification/win64-registry-capacity/verify.py --receipt /tmp/registry.json
python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/win64-sdk.json
```

`--prior PATH` supplies the directory of the preceding native executables
for direct boundary comparison. The checked-in wide receipt uses 4,097
actual package directories (including compatible and incompatible
versions of the same package) and a 474,200-byte randomized registry,
selecting two packages and the expected stable version 1.1.4096 even
with a malformed higher candidate, a prerelease and a build-metadata
tie. Standalone resolve/check/compose and integrated fresh/reviewed/replay
produce the independently expected locks and exact COFF executable (29).
Old 128-candidate and 64 KiB byte boundaries are tested independently:
128 records/74,257 bytes succeed, and the prior tool refuses both 129
records and the wider 128-record registry. A >1 MiB registry is parsed
successfully, then allocator failure under the same input is rejected.
The wide receipt records 22 refusal cases. The full SDK test reruns this
fixture on the twice-source-rebuilt G2 native tools.

This is Linux Win64 ABI harness verification, not a Windows OS run.
Selected graph (48 pins), 2,048 active requirements, 512 candidate
loads/12,000 visits, workspace/use rows (128), workspace/review/lock
buffers (64 KiB), target object/ABI constraints and OS resource/path
boundaries are independent and not claimed removed by this change.
