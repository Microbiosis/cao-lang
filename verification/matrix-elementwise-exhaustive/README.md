# Native matrix elementwise oracle

The independent test harness uses 1×1 typed matrices to cover every u8 pair and every u16/i16 left operand against eight right-operand boundary classes: 0, 1, 32767, 32768, 65535, equality, successor, predecessor. It checks both add and subtract, the output tag, exact signed/unsigned result, overflow status and sentinel bytes outside or on failure.

Two x86-64 Cao compiler generations emit the target package object. The independent ELF validation linker and native Cao COFF linker build the supplemental images; the oracle runs in empty PATH. The separate managed package tests cover multi-element matrices, typed composition, package/provider upgrade, native linking and old-lock replay. ARM64/RISC-V64 runs are QEMU-user, and Windows runs use the Linux Win64 ABI harness.
[Acceptance](acceptance.json): 2,228,224 comparisons per target, 8,912,896 total; [managed SDK regression](sdk-regression.json) records package upgrade and replay results.

```sh
python3 -B verification/matrix-elementwise-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --clang /path/to/clang --ld /path/to/ld.lld --receipt receipt.json
```
