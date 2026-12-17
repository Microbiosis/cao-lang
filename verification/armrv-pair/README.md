# ARM64 / RISC-V64 two-object locked native link

`cao-prel-link-pair` takes an independently locked application object and
provider object. Both are ELF64 little-endian ET_REL for the running target.
The app defines `_start` and has an unresolved reference to `provider`; the
other object defines `provider`. The linker resolves that reference using
ELF symbol and relocation records, aligns each code block, applies the real
target PREL32 relocation to the app, and emits a runnable static ELF.
No host shell, external linker, assembler or C toolchain participates in
authoring, linking or running the resulting program.

Use `--author-app` and `--author-provider` on separate CBI2 packets:
four magic bytes, three little-endian u32 sizes (source, ABI, object),
then those byte strings. The tool returns a CBL2 record: four magic bytes,
five u32s (ELF machine, role 1/2, and the same three sizes), their three
64-byte lowercase SHA-256 strings, then the snapshots themselves. With
no option, provide exactly two concatenated CBL2 records, application
first. The successful output is plain ELF (no receipt byte).
These are integrity records, not signatures. Source snapshot hashing
does not establish that it produced an object.

This version does not allow arbitrary text/data sections or symbol sets:
each object has one nonempty allocated executable section, up to 4096 bytes,
with power-of-two alignment from 4 through 64. The ABI declaration is
exactly `cao-abi-v1\nprovider(u32)->u32\n`. Only one cross-object PREL32
relocation with zero addend is accepted in the application's text
(AArch64 PREL32 or RV64 32_PCREL), and none in the provider's text. No full
SDK, standard-library dispatch, general ELF compatibility or physical-device
test is claimed.

## Reproduce

```sh
# Set QEMU_BIN_DIR if qemu-aarch64 and qemu-riscv64 are not in /usr/bin.
bash verification/armrv-pair/build.sh --replay
python3 verification/armrv-pair/verify.py
# Optional matching-architecture Cao rebuild, followed by the same tests:
python3 verification/armrv-prel-lock/replay-native.py arm64 --pair --cache ./replay-cache
python3 verification/armrv-prel-lock/replay-native.py riscv64 --pair --cache ./replay-cache
python3 verification/armrv-pair/verify.py --rebuilt ./replay-cache
```

The normal replay uses the pinned Cao compiler and a target-native Cao
emitter. The development reference (C/assembly and the two sets of
assembler fixture sources) can be regenerated with Clang/LLD using
`--reference`. Those developer tools are not needed for a distribution
replay or the native entry. The two fixtures genuinely differ: the
application's provider symbol is undefined, and the second object's provider
definition supplies the function that is actually called. Both programs
return 42. Changing that external function and authoring a fresh lock
makes both return 43; reusing the stale lock produces no program.
