# ARM64/RISC-V64 PREL32 locked object slice

The Cao-emitted native ELF tool supports an explicit `--author` mode.
It reads an ELF64 little-endian ET_REL input of its own architecture and
emits a CPL1 frame: magic, little-endian u32 ELF machine, little-endian
u32 byte count, 64 lower-case hexadecimal SHA-256 digits of the original
object, and the exact object bytes. The tool checks basic ELF identity
when authoring. A CPL1 record is an integrity record, not a signature.

Without arguments the tool accepts only CPL1. It validates the complete
frame, expected architecture and exact bytes; malformed input produces
no executable. It stages a sealed copy and enters the native PREL32
composer in the same process, with no external commands. The composer
owns relocation checks. The existing appended A8 output is the composer
receipt; remove it when saving the ELF. The new gate is not part of any
general SDK command yet. One limited same-object PREL32 relocation and
the existing same-object native ABI probe are the verified scope.

Run `python3 verification/armrv-prel-lock/verify.py` with QEMU user mode
available (set QEMU_BIN_DIR to its bin directory if needed). This drives
native author and compiler on each target, verifies the bytes via an
independent SHA-256, confirms actual application exit 42, and checks 13
negative frames and objects per target. The .c/.S/.ld files are optional
development references for the emitted machine code, not SDK runtime
inputs. Rebuild the distributed native binaries from
`source/runtime/linux-arm64-prel-lock.cao` or
`source/runtime/linux-riscv64-prel-lock.cao` with Cao and run the target
emitter. This is not two full SDK generations or real-device evidence.

Acceptance: the pinned x86-64 Cao built both target emitters with
empty PATH; running each emitter in matching QEMU reproduced
its distributed tool byte for byte:
- ARM64: 1fa7c2d4de0d3b9811aa0e193558ae50b7e1f6c73149568e454312dc743cb4bb
- RISC-V64: ec6ac6cad86302cc4b5d87792e05444b1e06d88d84e4aca397f0b76d1db4bd48

The author checks basic ELF identity, not arbitrary relocation
validity. A freshly re-locked unsupported relocation passes the gate
but is refused by the composer without output.

### Target-local source replay

With QEMU user mode available, invoke the target compiler included under
`bootstrap/linux-<target>/cao`, rather than the x86-64 compiler:

```sh
python3 verification/armrv-prel-lock/replay-native.py arm64 --cache ./replay-cache
python3 verification/armrv-prel-lock/replay-native.py riscv64 --cache ./replay-cache
python3 verification/armrv-prel-lock/verify.py --rebuilt ./replay-cache
```

The replay splits the emitter source at byte output instructions, restores
the byte accumulator at each split, and uses the corresponding target Cao
under QEMU to compile and run each piece with an empty tool PATH. The final
executable must match the distributed binary before the verifier can use
it. Re-running with the same cache resumes validated byte chunks;
shard outputs remain separate from the distributed executable. This
checks source reconstruction of the lock gate, not the entire SDK.
The verifier also compares the author against an independent SHA-256
oracle for every suffix length from 0 to 127 bytes on both targets.

Verified target-local replay and full gate checks: see target-replay.txt.
