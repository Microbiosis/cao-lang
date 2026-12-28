# 16-bit ordered selection

Native `cao-number` umin, umax, smin and smax operate on the low 16 bits of their arguments. This supplemental oracle covers every 16-bit left operand against eight right-operand boundary classes: 0, 32767, 32768, 65535, equality, +1, −1 and complement (modulo 65536). Signed comparison uses an independent unsigned rank transform (xor 0x8000), and argument high bits are deliberately nonzero. All four results and status fields are checked.

Two x86-64 compiler generations emit the released Cao object source per target; independent ELF toolchains prepare test images, while Win64 uses the native Cao COFF builder. The actual images run in empty PATH. QEMU-user is not physical hardware; Linux Win64 ABI does not mean Windows OS acceptance. Separate managed SDK tests exercise real package lookup, native linking, provider upgrade and old locks.

```sh
python3 -B verification/minmax-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --llvm-mc /path/to/llvm-mc --arm-ld /path/to/aarch64-linux-gnu-ld \
  --rv-ld /path/to/riscv64-linux-gnu-ld --receipt receipt.json
```
