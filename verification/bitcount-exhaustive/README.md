# 16-bit bit-count exhaustive oracle

For each target, both native Cao generation compilers emit the published
`cao-number` object and must produce identical bytes. A separate shift-loop
checker calls `uclz` and `uctz` for all 65,536 u16 inputs, including zero,
nonzero high input bits and unrelated second arguments. It checks the full
result/status contract and exits nonzero on the first difference.

This supplemental check uses independent ELF developer linker fixtures on
Linux, and Cao's native COFF builder for the Windows image. The ordinary
managed SDK tests independently exercise the production native link and
lock/replay entry points. ARM64/RISC-V64 use QEMU-user; Windows is Linux
Win64 ABI, not Windows OS.

```sh
python3 -B verification/bitcount-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --llvm-mc /path/to/llvm-mc --arm-ld /path/to/aarch64-linux-gnu-ld \
  --rv-ld /path/to/riscv64-linux-gnu-ld --receipt receipt.json
```

The reference assembler and test runner are developer verification tools only.
