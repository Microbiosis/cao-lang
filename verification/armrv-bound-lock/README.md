# Bounded native ARM64 and RISC-V64 binding lock

This opt-in tool adds an independently hashed source snapshot, ABI declaration
and target object to the existing same-object PREL32 link. It does not replace
the CPL1 tool. The source bytes are locked as metadata, not proof that they
produced the object. The single recognized ABI record is exactly
`cao-abi-v1\nprovider(u32)->u32\n`. The native tool requires one global default
visibility provider function in an executable section and checks that the
link's PREL32 record actually refers to it with zero addend. This is binding
validation for one ABI profile, not type inference from ELF or a general linker.

`--author` reads CBI1: magic, three little-endian u32 lengths (source, ABI,
object), then their concatenated bytes. It emits CBL1: magic, ELF machine u32,
the three u32 lengths, their three 64-byte ASCII lowercase SHA-256 digests,
then all three original snapshots. Without arguments, the tool takes only
CBL1 and refuses mismatches before invoking the same-process composer
with the sealed object. The composer still emits its final A8 receipt byte
after the linked ELF. A CBL1 record is for integrity, not authentication.

```sh
# Set QEMU_BIN_DIR if qemu-aarch64 and qemu-riscv64 aren't in /usr/bin.
bash verification/armrv-bound-lock/build.sh --replay
python3 verification/armrv-bound-lock/verify.py
python3 verification/armrv-prel-lock/replay-native.py arm64 --bound --cache ./replay-cache
python3 verification/armrv-prel-lock/replay-native.py riscv64 --bound --cache ./replay-cache
python3 verification/armrv-bound-lock/verify.py --rebuilt ./replay-cache
```

The first command uses x86-64 Cao to cross-compile both emitter sources,
then executes the emitters under matching QEMU. The target-local commands
instead use each target's Cao compiler via QEMU with an empty tool PATH.
They reconstruct this specific tool, not an entire SDK. The suite mints and
checks both original and changed-provider locks; they produce programs that
exit 42 and 43 respectively. A stale lock on the changed provider, unknown ABI,
lost or mismatched provider symbol, bad relocation and malformed frames are
refused without output. Development Clang/LLD is only needed to change and
regenerate the optional machine-code reference (`--reference`), not for Cao
source replay, authoring, linking or running the application.
