# ARM64 and RISC-V64 native PREL composition
This stage adds an ELF64-to-ELF64 component with no child process,
temporary file, shell wrapper, external linker, or C runtime at build time.
The checked-in Cao sources emit complete static Linux executables. Their
instruction bytes were derived from a freestanding development reference;
the target Cao rebuild and actual composition do not run a C compiler.
This is not yet a full bound SDK.

From the repository root, on the target Linux architecture set
`target` to `linux-arm64` or `linux-riscv64`. Use absolute paths to
a previous Cao compiler and the output files. From a native shell:

    PATH=/nonexistent ./bootstrap/$target/cao source/runtime/$target-prel-compose.cao ./emit-compose
    PATH=/nonexistent ./emit-compose > ./prel-compose
    chmod +x ./prel-compose
    PATH=/nonexistent ./prel-compose < input.o > output.frame

Input is a complete raw ELF64 ET_REL of at most 65,536 bytes, with exactly
one nonempty allocated executable `.text` section, a unique `_start` in
that section, and one RELA section targeting it. Each entry must have the
target's PREL32 data relocation kind, aligned in-section patch range,
in-section symbol and result, and representable signed addend. Reject
overlapping patches and unsupported ELF flags. Nonallocated debug
metadata is not linked. RISC-V accepts an optional RVC flag but does
not decode or validate payload instructions.

Success emits one static RX ELF64 followed by A8. Rejects produce an
exit status of 1 and no bytes; output I/O failure produces status 2.
A publisher must require exit zero, the exact expected length and A8
before saving an executable, and must strip A8. Only run trusted code.
The fixture test separates the final receipt and keeps that check outside
the component; no host step extracts sections, resolves the symbol,
or applies relocations. Unsupported: multiple inputs, allocated data
sections, calls/branch relocations, library ABI dispatch, and object locks.
