# caolib: dynamic workspace and ordered use capacity

The normal Zig manager no longer uses the former 64 KiB workspace snapshot
or 128 combined require/use row quotas. The existing ordinary-file snapshot
reader checks actual size, SHA length and exact EOF. Requirements and ordered
uses grow independently on demand. Duplicate use rows are intentionally kept.
CAO-WORKSPACE 1/2 and CAO-DEPS-LOCK 1 disk formats are unchanged.

The CDL2 lock writer already streams structured rows, so the host no longer
rejects a long use vector before invoking it. The host compares each returned
canonical row and exact output length; reviewed locks must match the original
workspace and manifest/dependency hashes and all ordered use rows.
CEP1 has a count and index byte, not a workspace-size field: the manager
sends batches of at most 128 entries, with the same allowed-effect mask,
fresh input/output for each batch, and validates the three-byte receipt.
A failure index is resolved relative to the batch start. No fallback to Zig
policy is made when the native policy gate is selected. CAC1 constraint
batches retain their existing semantics.

This change is deliberately limited to lock/check/vendor/build/exe and their
default or native-gated source path. CSP1's independent replay-plan consumers
had a 128-fragment capacity at this release. The manager explicitly returned
`ReplayPlanCapacity` for a larger requested replay plan. This boundary was subsequently removed by [CSP1 ordinary plan capacity](../csp1-plan-capacity/README.md); the historical receipts remain unchanged. The general 12,000-step
dependency search guard, protocol field lengths, OS resources, and target
ABI limits are not relaxed here.

## Reproduce

Use Zig 0.17.1, `-O ReleaseSmall`, for x86_64-linux-musl,
aarch64-linux-musl, riscv64-linux-musl, x86_64-windows-gnu.
Build the seven native profile helpers from their `source/tools/workspace-*.cao`
sources (names and invocation documented in ../workspace-lock/README.md).
Run each public manager entry with an empty PATH:

```sh
python3 verification/caolib-workspace-capacity/verify.py x64 NEW_X64 OLD_X64 PROFILE QEMU_DIR x64.json --count 4097
python3 verification/caolib-workspace-capacity/verify.py arm64 NEW_ARM64 OLD_ARM64 PROFILE QEMU_DIR arm64-positive.json --distinct 8 --large-only --capture-positive ARM_FIXTURE
python3 verification/caolib-workspace-capacity/verify-cross-closure.py arm64 NEW_ARM64 PROFILE QEMU_DIR ARM_FIXTURE arm64.json
python3 verification/caolib-workspace-capacity/verify.py riscv64 NEW_RV OLD_RV PROFILE QEMU_DIR rv-positive.json --distinct 8 --large-only --capture-positive RV_FIXTURE
python3 verification/caolib-workspace-capacity/verify-cross-closure.py riscv64 NEW_RV PROFILE QEMU_DIR RV_FIXTURE riscv64.json
python3 verification/caolib-workspace-capacity/verify-batches.py NEW_X64 PROFILE batches.json
```

Tests generate real package files and compare an independently constructed
canonical lock, exact source concatenation and the actual executable from
both manager paths. The full x64 test also vendors with the native profile, rebuilds offline, and verifies late missing/forbidden effects, malformed rows, tampered locks, symlinks and non-overwrite behavior. The cross-runtime receipt separately verifies the captured real native/default products, default vendor/offline rebuild and late denial in both modes, corrupt lock and oversized plan refusal. Omit --capture-positive for the longer full native-profile vendor and negative sequence on QEMU. The small batch fixture covers zero uses and the
127/128/129, 255/256/257, 385 seams, including refusal at the very last
use. An ordinary 128-fragment CSP1 plan is checked byte-for-byte.

ARM64/RISC-V64 execution is under QEMU-user, not physical hardware. The
Win64 Zig manager is cross-built, not executed on Windows OS. No change to
the Cao compiler or native helper sources is included; the manager itself
is not claimed to be self-hosted in Cao.


## Verified results

| Platform | Distinct fragments | Ordered use rows | Root requirements | Workspace bytes | Lock bytes |
|---|---:|---:|---:|---:|---:|
| Linux x86-64 | 4,097 | 4,098 | 1,024 | 351,422 | 623,136 |
| Linux ARM64 | 8 | 1,026 | 1,024 | 102,590 | 156,192 |
| Linux RISC-V64 | 8 | 1,026 | 1,024 | 102,590 | 156,192 |

All three exact independently reconstructed locks, composed sources and
default/native executables matched; each executable actually printed 1.
X64 tested 17 rejection cases and the 127/128/129 boundary. The separate
CEP1 batch suite tested 33 cases, including empty policy and multi-batch late
denial. The 100 small resolver oracle cases (34 accept, 66 reject), strict
library effects and Linux x64 real multi-object ABI regression passed.
The Win64 managed workspace regression used the new Linux-host manager;
the full Win64 SDK regression rebuilt the unchanged compiler and all 11
native tools twice using the Linux Win64 ABI harness, not Windows OS.
Four manager targets rebuilt twice with Zig and identical binaries; unchanged
Cao compiler G1/G2 rebuilt natively on x64 and emitted all four target
products byte-for-byte. Matching ARM/RV compiler executable ran the generated
applications under QEMU-user; no new target-native ARM/RV full compiler
self-rebuild is claimed. Receipts are in this directory.
