# Linux x86-64 native SDK replay verification

From the distribution root, run:

    bash verification/linux-x64-sdk-replay/verify.sh /absolute/new/result

This never overwrites an existing result directory. The first generation is
built with the distribution's boot compiler; that generation then rebuilds
the native SDK from source, including its rebuilder and split-segment linker.
Both builds use an empty effective PATH. The harness compares both generation
trees, requires their complete sorted file list and hashes to match the
release catalogue, and stages rebuilt tools to validate app, standard
library and four independently locked third-party objects on the same build.
It also checks the direct executable path with separate RX and R-- load
segments, the ordinary locked path with PC32/PC64 read-only tables,
and independently mapped writable storage and absolute relocations in the
freestanding path.
Both generations separately reproduce the single-import and bound dynamic
ELF writers. The dynamic fixture suite then uses those reconstructed tools
in the isolated SDK and runs different shared-library configurations. Earlier builds may be compared by passing two extra absolute
generation paths; that mode verifies products without recreating them.
An identical but incomplete or stale pair is rejected before loading either
generation. The replay also exercises PC64 provider references, GOT-indirect
function calls, eight versioned/data imports with sectionless DSOs, and eight independent DSOs.

GNU as is only used to prepare fixture objects, and GNU ld is only used in
the independent relocatable-output check. The packaged caolib is exercised
as a caller, not self-hosted or rebuilt here. This is a Linux x86-64
verification, not Windows, ARM64 or RISC-V64 SDK acceptance.

The reference catalogue `linux-x64-g2.sha256` records the 83 expected
products. For the shared-library discovery update, the changed bound
scheduler and bound driver were independently rebuilt from the Cao
emitters and compared byte for byte. The DSO scanner's readable C
development reference is not an input to the SDK replay. The added native archive helper and its emitter are now part of the fixed-point catalogue. `verify-native-archive.sh` selects GNU short/long names, BSD inline names and actual ELF symbols, including an archive without an index; four selected objects link to the identical runnable image as four separate objects. Wrong object locks and malformed/ambiguous archives are rejected. This is an explicit selector, not recursive archive extraction.

Run verification/linux-x64-sdk-replay/verify-catalogue-gate.sh with Bash
to test rejection of empty, stale, mismatched and non-regular generations.

## Combined static workspace + linker replay

The workspace profile and native link profile can be staged together without
using release executables for the tested commands. Rebuild each profile twice
in empty PATH (G0→G1→G2), then run:

    bash verification/linux-x64-sdk-replay/verify-workspace-closure.sh /abs/new-result /abs/link-G1 /abs/link-G2 /abs/workspace-G1 /abs/workspace-G2

Use the release `cao-sdk-rebuild` to start the linker profile and compile
`source/runtime/linux-x64-workspace-rebuild.cao` into the workspace seed as
described in the workspace lock guide. This harness checks the release link
catalogue and both generation pairs, combines only the rebuilt executables
with the static ABI metadata, and runs locked three/four-object workspaces
against their respective generation's link SDK. Both rebuilt profiles also exercise two/three/four explicit archive selections, native cohort author/replay with raw/selected/repacked objects, direct locked build, rejection of altered archive content and mismatched metadata, and reapproval of upgraded archives. It omits the old provider
text conversion tools. Newly reconstructed G2 also runs exact, range and
pinned source builds. No packaged manager is installed in the combined SDK;
the external oracle verifies fixture locks and expected artifacts only.
This is a static Linux/x86-64 integration check, not full manager self-host,
a Windows test, or a new dynamic linker acceptance.
