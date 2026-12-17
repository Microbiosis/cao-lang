# ARM64 and RISC-V64 ELF image components
The four `elf-{object-pack,rx-write}-{arm64,riscv64}.cao` variants are pure
Cao sources. Use the compiler for the host where the component will run;
its host and emitted ELF target are independent. ARM64 emits EM_AARCH64
(183), and RISC-V64 emits EM_RISCV (243), with zero ELF flags. The RISC-V
fixtures use only uncompressed integer instructions and no floating-point
calling convention. These components do not inspect the target payload's
instructions.

The ET_REL packer uses the same single-section frame described in the
[tool README](README.md). It does not create relocation sections. The
ET_EXEC writer uses the [RX frame contract](ELF-RX-WRITE.md). A driver must
require both the exact output length and A8 receipt before publishing a
file; an invalid input may have emitted an unsealed prefix.

These components are not a complete bound SDK. They do not replace the
x86-64 backend, patch target relocations, dispatch a target ABI, or by
themselves validate and link third-party libraries.

The matching `native-provider-elf-header-{arm64,riscv64}.cao` variants
check the architecture before accepting an object. They preserve the
[header receipt contract](NATIVE-PROVIDER-ELF-HEADER.md). In QEMU, the
new packer and reader on each architecture agreed on the actual section
table offset (472), five sections, and string-table index four. Changing
only e_machine back to x86-64, or truncating the input frame, gave no
receipt. The RX writers' actual ELF output on both architectures
executed a 12-byte target payload and returned exit status 23.
The AArch64 tools were rebuilt with the AArch64 Cao compiler under QEMU;
the RV64 tools were initially cross-built by x86-64 Cao and then run as RV64
under QEMU. This is not physical or full SDK acceptance.
