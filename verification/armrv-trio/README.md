# Three independently locked ELF objects, ARM64 and RISC-V64

`cao-prel-link-trio` links an application, the target's native standard
library `number.uadd` implementation (service 1/method 27), and an independently
authored third-party provider. Both calls use actual ELF relocation records
against undefined symbols in the application. The library adds two u16s,
returns Cao status 6 on overflow, and preserves result register 0 on overflow
at its own ABI boundary. The example application exits with status 6 without
calling the third-party provider on overflow. Otherwise the third-party
function transforms the result and the application writes its two-byte
little-endian value. The RV64 example encodes local branches with fixed
in-section displacements so the only text relocations are the two external
PREL32 records; the verifier detects a broken branch by running both paths.

There are three authoring options: `--author-app`, `--author-stdlib`, and
`--author-provider`. CBI3 is the same layout as CBI2 with new magic.
CBL3 is the CBL2 layout with new magic, roles 1 (application), 2 (standard
library), 3 (third party), and the exact shared declaration:
```text
cao-abi-v2
number.uadd(u16,u16)->u16;status=u16
provider(u16)->u16
```
With no option, the native command accepts exactly three concatenated
records in role order and outputs plain ELF. Each record binds the three
snapshots (source, ABI, object) with independent SHA-256 digests. Hashes
are not signatures or proof of source provenance. The two provider roles
cannot be swapped, even if frames are independently re-locked.

The native command also accepts direct calls: AArch64 `R_AARCH64_CALL26`
on a canonical BL instruction and RV64 `R_RISCV_JAL` on a canonical JAL to
`ra`. It checks the instruction, relocation location and destination before
encoding the displacement. The direct-call fixture contains no PREL32
trampoline slots. The existing PREL32 type remains supported.

A third-party object may also contain one aligned 32-bit read-only
constant and a local PREL32 reference in its text. The linker checks the
object symbol, patch site and zero addend, then maps that constant in a
separate non-writable, non-executable load segment. This does not affect
objects without the read-only word.

A third-party provider may itself import and directly call the independently
locked standard-library function. The linker checks that the branch lives
in that provider's function, patches a backward displacement to the
standard library, and rejects other provider imports. The dependency
fixture keeps the read-only constant and checks that relocking a deliberately
different standard library changes the result twice, once per caller.

This remains a bounded experiment, not an SDK: one code section per object,
one shared ABI, two application relocations, an optional provider call and the optional provider constant
reference, all with zero addends. No writable data or arbitrary object graph.

```sh
# Set QEMU_BIN_DIR if the target runners aren't in /usr/bin.
bash verification/armrv-trio/build.sh --replay
python3 verification/armrv-trio/verify.py
python3 verification/armrv-trio/verify-ro.py
python3 verification/armrv-prel-lock/replay-native.py arm64 --trio --cache ./replay-cache
python3 verification/armrv-prel-lock/replay-native.py riscv64 --trio --cache ./replay-cache
python3 verification/armrv-trio/verify.py --rebuilt ./replay-cache
```
The replay from pinned Cao uses no C toolchain, assembler or external linker
to reconstruct the distributed tool and three object files from checked-in
Cao byte emitters. Development-only `--reference` uses Clang/LLD to regenerate
the machine-code references, including the library's assembly implementation.
It is not general high-level source compilation. Matching-target replay
rebuilds the linker itself. Actual native programs are exercised in QEMU, not
on physical hardware. Cases include carry, maximum u16, overflow, and
returning different data after reauthoring the changed provider; stale locks,
overlap and duplicate-provider relocations are refused.

### Public package-manager path

`python3 verification/armrv-trio/verify-workspace.py` creates an offline
registry with three source packages, resolves the application's two
dependencies, authors distinct CBL3 records for their Cao emitter source
snapshots, then invokes `caolib deps-exe --armrv-objects`. The linked result
must match the direct CBL3 route byte for byte. The test also checks correct
output and overflow, rejects incompatible target, swapped locks, a changed
resolved lock, changed package contents and a stale object, and leaves a
pre-existing executable untouched. Use `--matching-manager` to run the
matching caolib distribution under QEMU as well as the x86-64 cross path.
Pass `--direct-app` to test fresh and replayed locks with the direct-call
application instead of the PREL32 fixture. Add `--readonly-provider` to
exercise a separately mapped provider constant, including a changed constant
that may only be used with freshly authored locks. Or use
`--provider-dependency` to exercise both features with a provider whose
package manifest also requires the standard library. For isolated
instruction, image and runtime checks, run
`python3 verification/armrv-trio/verify-ro.py --provider-dependency`.

The same test also exercises explicit `deps-exe --armrv-author TARGET ABI`:
fresh package-authored objects yield the same ELF as pre-authored locks;
a changed provider returns 43 instead of 42 only with fresh dependency
resolution and freshly authored object locks. Wrong ABI, the stale
resolution and stale provider lock all fail rather than silently falling back.

### Isolated, matching-target package acceptance

After rebuilding both trio linkers with the two matching-target
`replay-native.py ... --trio --cache ./replay-cache` commands above, run:

```sh
python3 verification/armrv-trio/verify-workspace.py \
  --provider-dependency --target-only-rebuilt ./replay-cache
```

This stages a clean SDK with only the matching target's distributed package
manager and compiler plus the newly rebuilt trio linker. Both dependency
resolution and build run under the matching QEMU with an empty PATH. The
same program is built from existing object locks and by authoring fresh
object locks, and the test reruns after changing a provider and resolving a
new dependency lock. A subsequent standard-library update invalidates that
lock and affects both callers once the library is relocked. Removing the target compiler or rebuilt linker makes
the build fail without publishing a partial output. No x86-64 Cao tool,
host C toolchain, assembler or linker participates in those product steps.
Python stages test data; QEMU runs guest tools. The compiler and package
manager themselves are not rebuilt by this check, so this does not establish
full SDK self-hosting or physical-device acceptance.

### Repeated calls and non-relaxed RISC-V calls

The application can contain up to 16 bounded relocation sites to the two
existing exports, including repeated calls to the same provider. AArch64
uses CALL26, and RISC-V accepts JAL or canonical non-relaxable CALL/CALL_PLT
(AUIPC plus JALR using ra). The provider's existing optional call to the
standard library can also use the RISC-V pair. All sites must be disjoint
and fully contained in executable text; the source instruction and zero
addend are validated before applying any patch. RISC-V relaxation is not
supported.

`verify.py` covers real assembler app and provider objects, the successful
repeated call, the overflow exit and rejected relocation inputs.
`verification/workspace-replay/verify-target-objects.py --multi-call-fixture`
exercises the same application through the public static build and lock
entry when supplied with an isolated matching SDK. This is still a fixed
three-role application, not an unrestricted ELF linker.
