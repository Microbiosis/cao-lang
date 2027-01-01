# Windows AMD64 native COFF object cohort capacity

The CMX1/CMX2 linker and integrated workspace resolver no longer
impose a fixed sixteen-object or combined object/import quota.
The public CMX and CWB3 formats are unchanged.

* The incoming count must fit the actual u32 packet length, with an
  eight-byte header and at least 24 bytes for each length-prefixed entry.
  Allocate ordinary object descriptors on demand, and append recursively
  extracted archive members using the same checked geometric vector.
  Allocate the stable section order from actual selected section counts.
* Managed discovery collects the selected package's real object/source
  declarations into a reusable dynamic vector, sorts them in lexical
  order, verifies each private snapshot's SHA-256 and serializes the exact
  packet with checked length arithmetic. Keep selected package order,
  exact source and provider locks, and atomic output behavior.
* Independent limits remain: u32 frame length, actual allocation/I/O,
  16 supported sections and the then-current 256 symbol/relocation rows per object/section
  (symbol rows later made dynamic: [symbol capacity](../win64-symbol-capacity/README.md)),
  4,096 archive records/candidates, six short imports, fixed scalar-pair
  ABI, and 64 KiB linked image. These are not all format-level limits.
  No expanded cap has merely been replaced with a larger fixed count.

## Checks

```sh
python verification/fixtures/win64-coff-provider/verify-multi-link.py
python verification/fixtures/win64-coff-provider/verify-imports.py
python verification/fixtures/win64-coff-provider/verify-aslr.py
python verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/win64-object-sdk.json
```

The COFF test uses live cross-object tail jumps, not unused padding:
16/17/65/129 ordinary objects produce 63/64/112/176 through explicit and
recursive archive routes. Two archives are also exercised. The old
16-object entry is byte-identical; the prior executable rejects the
17th explicit or expanded archive object and the prior managed executable
rejects the 65-entry workspace. Optional absolute
`CAO_WIN64_PRIOR_MULTI` and `CAO_WIN64_PRIOR_BUILD` point to those prior
executables. The actual 65-object mixed prebuilt/Cao source package and
the equivalent 65 selected objects via a source archive both execute 89
in fresh/reviewed/replay with exact locks and outputs. Prior 16-object
upgrade and locked replay remain 40/41 and 40. Missing/duplicate symbols,
forged packet count, late snapshot tamper, corrupt lock, and injected
allocation failure reject without output. The import test executes 65
ordinary object/import entries (including actual three external calls)
from explicit or archived inputs and returns 42. The 65-object CMX2
chain retains actual DIR64 relocations, returns 66 at all three
Linux harness load bases.

Native Windows x64 instruction/ABI verification via the Linux PE
fixture harness with empty PATH, **not Windows OS acceptance**.
The SDK test reconstructs all distributed native tools and the compiler
from corresponding Cao source in two generations, then runs its
workspace/COFF/stdlib regressions against the second generation.
The C reference is for development and regeneration, not the deployed
toolchain's runtime or rebuild dependency.
