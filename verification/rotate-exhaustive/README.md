# 16-bit circular rotation oracle

For each target, two independently rebuilt compiler generations emit the
published Cao source package as identical native object bytes. A separate
one-bit recurrence checks rotate-left and rotate-right for every 16-bit
value and every count residue (16); the input registers also carry unrelated
high bits and noncanonical counts. The result and success status must match.

Linux ELF developer linkers prepare the isolated oracle executables. Windows
uses the native Cao COFF builder. All resulting executables run in an empty
PATH; ARM64/RISC-V64 run under QEMU-user, Windows under Linux Win64 ABI.
The managed SDK tests separately exercise real package resolution, object
locking and linking on all four targets.

```sh
python3 -B verification/rotate-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --llvm-mc /path/to/llvm-mc --arm-ld /path/to/aarch64-linux-gnu-ld \
  --rv-ld /path/to/riscv64-linux-gnu-ld --receipt receipt.json
```
