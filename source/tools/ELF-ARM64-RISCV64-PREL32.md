# ARM64 and RISC-V64 signed PC-relative data relocation
These filters are pure Cao, compiled by a preceding Cao compiler. They
consume raw ELF64 RELA records for exactly one target relocation kind:
AArch64 `R_AARCH64_PREL32` (261) or RISC-V `R_RISCV_32_PCREL` (57).
The calculation `S+A-P` uses the existing architecture-neutral
[rel32 patcher](NATIVE-PROVIDER-REL32.md). These are signed **data**
relocations, not instruction branch relocations.

Each input row is A5 + 24 raw ELF64 bytes; end of stream is A6. Each accepted
row emits position (u24), normalized kind (u8, **2 = signed PREL32**),
nonzero symbol index (u16) and signed addend (i32), all little-endian.
A8 denotes a complete successful stream. Other types, out-of-range fields,
noncanonical sign extension, and malformed/truncated frames yield no final
A8. Output before a rejected row is provisional and must not be used.

On ARM64 and RISC-V64 QEMU, each filter read a real target object's
`.rela.text` row. The Cao patcher emitted displacement 4, the target
ELF writer produced a sealed executable, and the target payload followed
the patched pointer to load its exit status, 23. A developer test
harness selected the object section/symbol and copied the patch bytes;
it is not the SDK driver. Retained limitations include section ownership,
multiple objects, instruction relocations, target ABI dispatch and
bound SDK self-rebuild.

Positive relocation program SHA-256:
- ARM64: cf7ee57ede4e48d5af1f6277606f2fe842ea290b54e0b9118859566bdab2bf6f
- RISC-V64: 442a6d6b3e9fd3cef214f107d5ff4d65a849a7d6f60c007d9f70e821214bf35a
