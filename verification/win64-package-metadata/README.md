# Native Win64 per-package metadata capacity

The standalone Win64 resolver and the integrated native workspace builder
previously stored `cao.package` and `cao.deps` in fixed 64 KiB buffers and
limited the combined dependency/effect rows and export rows to 128.
Both now reuse geometrically expanded ordinary-file snapshots and check EOF,
safe paths and SHA-256 over the exact bytes before parsing. Metadata lengths
and table counts use 64-bit values; SHA's bit-length representation and
checked allocation are the limits rather than the old metadata quota.
Buffers are reused across candidate attempts, and the cumulative allocation
from geometric growth is bounded by the peak. There is no size pre-fill
or unbounded allocation based on untrusted file-declared sizes.

A manifest's number of rows determines the entry table and logical hash table
size. The open-addressed index compares full names and normalized duplicate
kind, including the existing shared namespace for raw and source-emitted
objects. Effects additionally match the actual kind. The index retains
effect declarations independently of their order. Its allocation is reused,
but only the current logical hash table is cleared. The native managed
object composer re-reads the same full manifest snapshot and checks its
approved digest before selecting object entries and verifying exact
object/source bytes. Existing canonical lock order and format, approved
replay, effect policy, and no-overwrite publication are unchanged.

This is **not** removal of the entire native Win64 resolver's size limits.
It retains the independently bounded registry/workspace/approved lock and
lock output buffers (64 KiB), 128 registry candidates/workspace rows, 48
selected packages, 2,048 active requirements, 512 candidate load attempts,
12,000 search visits, path and target-format limits, and 16 live object
members. The 129 requirements in the fixture are across 33 distinct
dependencies, not 129 separately selected packages.

## Reproduction

Use the known native reference development generator to refresh the two
Cao source emitters and PE products:
```
python3 verification/fixtures/win64-coff-provider/build-sdk-rebuild-reference.py --resolve
python3 verification/fixtures/win64-coff-provider/build-sdk-rebuild-reference.py --build
```
The reference C and its external toolchain are development oracles, not
distributed runtime dependencies. Rebuild and verify the tools through
Cao's own previous-generation native rebuilder and compiler:
```
python3 verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt sdk.json
python3 verification/win64-package-metadata/verify.py --prior PRIOR_WIN64_TOOL_DIR --receipt wide.json
python3 verification/win64-package-metadata/verify.py --entries 1024 --prior PRIOR_WIN64_TOOL_DIR --receipt medium.json
```
On Linux these run the known PE products through the Win64 ABI fixture
harness. A real Windows OS test requires native Windows AMD64; the
`--require-windows` SDK check explicitly refuses harness acceptance.

## Verified scope

The independent fixture builds 34 actual packages, 129 dependency records,
1,027 and 4,099 file/effect entries, independently constructs every manifest
and dependency lock, and creates a native managed COFF application containing
real raw and source-emitted objects. The respective manifest/deps sizes
are 144,120/87,300 bytes and 575,224/340,228 bytes. Standalone exact lock,
approved check, source compose, integrated fresh managed build, approved
managed build, and provider lock replay produce identical bytes and execute
exit 29. The old 128-entry boundary yields identical lock bytes, 129 fails
previous and succeeds new; wide case fails predecessor. Invalid higher
version rolls back to the valid wide package. 27/29 explicit refusals include
late duplicate and object namespace collision, unknown/wrong-kind/duplicate
effects, missing or forbidden object effect, truncation, tampered late
source, ordinary-file/reparse checks, allocation failure of the actual
wide snapshot (the smaller package succeeds under the same cap), and output
overwrite safeguards. The verification uses the Linux Win64 ABI harness,
not a Windows OS claim.

The final candidate also passed the full Windows SDK G1/G2 source rebuild
under the Linux Win64 ABI fixture: compiler plus eleven native tools match
their distributed hashes in both generations; G2 independently ran the
4,099-entry managed metadata fixture, earlier wide payload/CMX/CWB3,
archive/import/relocation/COMDAT and native workspace regressions, 1,244
linear-algebra and 22,920 integer method comparisons. See sdk-rebuild.json
for the verified generations and G2 metadata result. The compiler and
non-Windows targets were unchanged in this slice.
