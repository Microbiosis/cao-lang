# ARM64/RISC-V64 dynamic archive candidate index

The native CBL3 trio linker accepts ordinary same-target GNU and BSD archive
members without a fixed 64-candidate quota. The complete locked CMR1 payload
is still checked before use. Archive descriptors and compact export-name
offsets grow on demand via checked 64-bit mapped allocations. A validated
ELF64 symbol row accounts for each exported name; a member requires an ar
header and at least an ELF header. The enclosing U32 payload length bounds
both counts independently of available memory. Invalid framing, metadata,
foreign or malformed ELF, allocation failure and representation overflow
refuse output.

Every member is fully validated once at archive scan time. Only immutable
name offsets (into the original private snapshot) and lengths are retained,
sorted per member by the existing length/byte-order rule. During recursive
selection, binary lookup of these names avoids repeatedly constructing ELF
section, symbol and relocation scratch tables for unselected members.
Selected objects are still parsed into the actual link slots and validated
during layout and relocation. Explicit definitions retain priority,
unresolved weak references do not pull archive members, archive/member order
breaks ties, and a missing or conflicting selected definition fails.
The original selected-object limit of 16 (including app, stdlib and provider)
and 14 provider CMR1 members remain; archive members are not equivalent to
selected link slots. This is not support for arbitrary archives, thin ar,
general dynamic linking, or unbounded address spaces.

Run the actual locked-image differential and managed workspace acceptance:

```sh
python3 -B verification/armrv-archive-index/verify.py QEMU_BIN_DIR \
  --baseline OLD_LINKER_DIR --managed --receipt /tmp/archive.json
python3 -B verification/armrv-archive-index/measure.py QEMU_BIN_DIR \
  --baseline OLD_LINKER_DIR --receipt /tmp/archive-benchmark.json
```

The development fixture encodes repeated ordinary ar records using existing
Cao tape loops, not a compiler extension. GNU and BSD member counts 16, 17,
32, 33, 64, 65, 128 and 257 exercise geometric growth and the old boundary.
Two containers jointly hold 128 candidates. The old linker rejects 65;
the current linker must emit the exact same executable as explicit objects.
Malformed unselected members beyond the old boundary, stale locks and
unresolved dependencies are rejected. Actual archive precedence is tested
with two differing definitions of the same name; the selected programs
return 24 or 25 for 9 + 10. The managed path retains the original complete
archive bytes in CBL3 and the source hashes in CMS1; no external archive
extractor is part of the build.

The benchmark additionally creates a real 128-export ELF object using Clang
19 (`--clang CLANG`) and places 62 copies among the two selected objects.
The workload uses identical locked bytes and requires byte-identical output
images. Five alternating host QEMU CPU-time samples show medians:
ARM64 0.125923 → 0.061524 s (51.1% lower), RISC-V64 0.133137 →
0.060170 s (54.8% lower). One-export, 16-member timing is noisy (ARM64
slower in these samples); do not generalize the gain to every archive.
1024-member one-export inputs complete on the new linker (both target
emulators, exact image). Peak RSS includes QEMU itself, not isolated guest
allocation, and is unchanged in the 64-member 128-export samples.
See [benchmark receipt](benchmark.json).

[Managed acceptance](managed.json): both matching target QEMU runtimes
compiled a 65-member ordinary archive from Cao sources, reconstructed the
actual private CMR1 and CMS1, linked and ran the application (24), replayed
the reviewed locks, and refused a changed source without publishing.
The existing three-explicit-role caolib entry also compiled a composite
source emitting those same archive bytes; both its author and reviewed
object-lock paths emitted the byte-identical application. Tests ran with
child PATH empty. [Direct acceptance](direct.json) covers the same
archive boundaries, and a 69-member archive resolving multiple named
function and data-only exports (actual output 89).

Regression coverage: 52 actual native direct profiles, legacy pair and
lock suites, wide raw CBL3/CMR1/object and dynamic merged pools, indexed
symbol stress with 1024 names and invalid relocation/definition checks,
native and caolib wide-object and pool managed workflows, and 1962 actual
linalg comparisons per target including version upgrades and old locks.
The x86-64 two-generation 85 linkage and 24 workspace products remain
byte-identical to the preceding verified release; 25 link and 40 workspace
profiles ran again. The [SDK reuse receipt](sdk-reuse.json) independently
checks unchanged compiler source, four compiler pairs, unchanged target
source and binary outputs and Win64 products. This update does not claim
a fresh Windows OS or physical ARM/RISC-V hardware test.

[Native dual-generation reconstruction](dual-rebuild.json): both current
matching-target compiler generations independently compiled and executed
the actual committed Cao byte-emitter source in 138 checked chunks;
all four products match the installed native linker and the official
target-local decoder byte-for-byte.
