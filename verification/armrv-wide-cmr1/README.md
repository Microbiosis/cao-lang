# ARM64/RISC-V64 wide composite object packets

Historical first-stage receipt. The subsequent [wide-object generation](../armrv-wide-object/README.md) supersedes its per-member and derived aggregate ceilings; the current direct verifier accepts formerly rejected wide members while preserving the old successful fixtures.

The native trio linker formerly capped the whole CMR1 provider packet at 65,536 bytes, even though the packet has independent U32 member lengths and up to 14 members. This revision checks the actual structural upper bound `8 + 14 × (4 + 65,536) = 917,568`, enforces the existing per-member (including an archive container) limit, exact lengths, member count, order, role, ELF validation, ABI, digest and trailing-byte refusal. Raw non-container ELF objects still cannot exceed 65,536 bytes. Existing CPL1/CBL1/CBL2 layouts, code/data pool limits, loaded-image and relocation constraints are unchanged. No new opcode, lock version, or arbitrary unlimited memory claim.

The native workspace builder spools the CMR1 aggregate to a private file rather than accumulating and copying the entire packet in two fixed buffers. Each ordinary compiler output is individually validated and its recorded length written once. Both CBL3 authoring and reviewed construction stream the actual same private bytes, compare exact locked payload and EOF, and publish an application only after native linker verification. An explicit third-role emitter may also emit an already packaged wide CMR1; caolib checks the same derived role-specific capacity, exact record size and wide-packet magic before the native SDK validates the members. caolib remains Zig-built, not self-hosted Cao.

The direct independent oracle uses padded valid ELF member objects (padding is non-loaded; code/data are unchanged). For sizes 65,535, 65,536, 65,537, 131,073 and the exact derived maximum 917,568 bytes, it compares minted CBL3 bytes and SHA-256, actual linked ELF byte identity, and executes the resulting application. Per-member overflow, count, malformed/truncated/trailing, same-length hash tamper and over-limit frames refuse output. These are packet capacity tests, not claims of 917,568 loaded code bytes. See [direct receipt](direct.json).

```sh
python3 -B verification/armrv-wide-cmr1/verify.py QEMU_BIN_DIR --receipt /tmp/direct.json
python3 -B verification/armrv-wide-cmr1/verify-managed.py QEMU_BIN_DIR --target arm64 --receipt /tmp/arm64-managed.json
python3 -B verification/armrv-wide-cmr1/verify-managed.py QEMU_BIN_DIR --target riscv64 --receipt /tmp/riscv64-managed.json
```

Both native target tool generations are rebuilt from committed Cao source in matching QEMU, comparing each compiled source chunk and the whole reconstructed executable against the independent development reference; the official native decoder output is checked separately. This is source-chunk reconstruction from the actual target compiler, not a claim of physical hardware or native Windows OS verification.

For the same small provider packets, baseline and candidate produce byte-identical CBL3 records; QEMU host wall-time medians vary under concurrent workload and are not a kernel-speed claim. [Same-input receipt](same-input.json). The two workspace-builder ELF writable zero-fill capacities decrease by 62,056 bytes (ARM64) and 60,773 bytes (RV64), rather than increasing with the new aggregate limit. [Segment measurement](memory.json).

The completed [target reconstruction receipt](dual-rebuild.json) contains all eight products and 210 exact compiled chunks. [Managed regression receipt](managed-regression.json): each target runs explicit 131,073-byte CMR1 and automatic discovery of a 65,537-byte packet, exact CMS1 source ledgers and reviewed/tampered locks; both also pass wide raw CBL3 and 1,961 linear-algebra comparisons. All 52 ARM/RV direct profiles, three legacy lock suites, 40 x86-64 workspace profiles and 25 x86-64 link profiles passed. Unchanged native SDK products and the Win64 ABI artifacts are checked by hash against their earlier verified generations ([reuse receipt](sdk-reuse.json)); Win64 is not claimed as a new physical Windows run.
