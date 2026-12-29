# Wide raw CBL3 sources

CBI3 and CBL3 encode source length, ABI length and ELF object length as
independent little-endian U32 fields. The native CBL3 reader previously
rejected raw sources above 65,536 bytes, despite the format and actual
allocation being able to represent longer sources. The workspace builder
also used fixed copies of the entire source and record, and the Zig
manager repeated that restriction.

The native linker's private snapshot length and SHA padded indices now
use 64-bit arithmetic. Each field is read and emitted separately;
the source is still hashed exactly, the ABI and parsed ELF are unchanged,
and truncated, wrong role/target, stale and trailing bytes are rejected.
The native workspace builder streams the private verified source and
compares the exact locked bytes in chunks, writing only to a private
frame until the native linker accepts it. The manager allocates based on
actual regular-file length within the representable fields.

No new lock version, language opcode or ABI was introduced. Source length
is nonzero U32; the actual ordinary compiler, available memory/disk,
ABI capacity, 64 KiB individual ELF/member/then-current aggregate CMR1 payload and other relocation/image constraints
remain independent. Legacy CPL1/CBL1/CBL2 lock profiles retain their existing
bounds. The aggregate CMR1 quota is subsequently superseded by [wide CMR1](../armrv-wide-cmr1/README.md); individual object limits remain. This is not an unlimited-size SDK.

```sh
python3 -B verification/armrv-wide-cbl3/verify.py QEMU_BIN_DIR --receipt direct.json
python3 -B verification/workspace-replay/verify-target-objects.py QEMU_BIN_DIR \
  --target arm64 --fresh-only --wide-raw-source
# Repeat with --target riscv64.
```

The independent direct oracle verifies each byte of minted CBL3 records,
Python SHA-256 digests, actual linked executable identity/output and
negative cases. It exercises the 65,535/65,536/65,537 boundary, 131,073,
1,048,577 and 16,777,217 byte sources, and *truncated* U32 edge headers
without asserting that a full 4 GiB source has been executed. The managed
test exercises actual Cao source emitters, all three raw roles, source
length/hash verification, fresh and reviewed manager builds, native
source locks, upgrade, old lock replay and same-size tampering. QEMU-user
is not physical board verification.

At an identical 65,536-byte source, prior and new authoring produce the
exact same record. On the two compiled native workspace builder ELFs,
zero-initialized writable segment capacity drops by 164,584 bytes (ARM64)
and 164,570 bytes (RV64), even though code grows slightly. CPU timing in
[measurement.json](measurement.json) is QEMU host time, not hardware
performance or evidence of universal speedup.

See [managed and SDK regressions](managed-regression.json) and the
[source rebuild receipt](sdk-rebuild.json). Both original ARM64
coordinator generations and both RV64 workspace-builder generations
completed. An executor transport interruption stopped the original long
RV64 trio coordinator jobs; their already compiled prefixes were
verified and every remaining source chunk was compiled by the matching
prior native RV64 Cao compiler in empty PATH. Both complete reconstructed
ELFs and the official native direct decoder outputs equal the distributed
G2 bytes; the wide direct test was rerun with these rebuilt G2 products.
This is explicit resumed source-compiler verification, not a claim that
the original interrupted coordinator invocations completed.
