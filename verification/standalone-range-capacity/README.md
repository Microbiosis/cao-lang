# Standalone Linux range resolver capacity

The independent native range executable is shared by the x86-64,
AArch64 and RV64 source SDKs. Its former 12,000 visits and metadata
loads counted a successful deterministic dependency walk against the
same budget used for exponential search. It now counts **alternate
candidate attempts**: the first range-compatible candidate tried in
each frame is free; a second or later candidate in that frame costs
one retry, including a retry after failed manifest/dependency loading.
The 513th alternate attempt fails without publishing a lock or bundle.
A single-choice unwind, rejected constraint, graph vertex, repeated
dependency declaration, and actual metadata read are not retries.

The existing registry's exact-name hash groups also index linked
candidate chains. Chains preserve physical row order and the unchanged
SemVer precedence/tie rule, while excluding unrelated names from the
candidate loop. They grow with input size and use a checked allocation;
no fixed per-name or total candidate quota is introduced. The same
selected-name lookup, manifest and dependency hashes, effect rules,
graph certificate, CSP1 source snapshots, exact/reviewed lock and
no-replace transaction remain mandatory. The optional CDP2 solver is
independent and was unchanged by this range release; its subsequent
[indexed search upgrade](../cdp2-search-capacity/README.md) is separate. The ordinary compiler, ABI, object-role
plans, filesystem/allocator and format boundaries are unchanged.

This change does not remove the need to examine constraints or
guarantee linear-time dependency resolution. It is a capacity
correction and removes unrelated candidate scans, not a guaranteed
end-to-end performance increase.

## Reproduction

Reviewable development reference generation follows the existing
`verification/csp1-plan-capacity/build-reference.sh` flow. The actual
Cao tools reconstruct the changed complete Cao source; x64 uses the
source-built chunk coordinator and two independently rebuilt compilers.
ARM64 and RV64 use the previous matching Cao source decoder and its
newly rebuilt generation, verified under QEMU-user. The reference
executables are not used as a substitute for source reconstruction.
The unchanged ARM/RV compiler source is emitted by the existing
bootstrap compiler and compared with the retained target compilers.

```sh
python3 verification/standalone-range-capacity/verify.py --target x64 --sdk SDK_X64 --count 12002 --old OLD_X64_RANGE --output x64.json
python3 verification/standalone-range-capacity/verify.py --target arm64 --sdk SDK_ARM64 --qemu-bin-dir QEMU_DIR --count 1024 --output arm64.json
python3 verification/standalone-range-capacity/verify.py --target riscv64 --sdk SDK_RISCV64 --qemu-bin-dir QEMU_DIR --count 1024 --output riscv64.json
python3 verification/standalone-range-capacity/verify.py --target x64 --sdk SDK_X64 --count 4096 --old OLD_X64_RANGE --compare-only --output timing.json
python3 verification/standalone-range-capacity/verify-small.py SDK_X64 OLD_X64_RANGE CAOLIB_X64 small.json
```

Actual large fixtures make the highest root version cyclic, forcing
deep unwind before a lower acyclic candidate is tried. The test checks
the independently generated lock, actual executable, identical
reviewed replay bundle, exact retry boundary 511/512/513 and refusal
of invalid/occupied outputs without leaked private staging. The
small differential test covers interleaved registry ordering, exact
tagged versions, build tie precedence, ranges, conflicts and cycles.
All runtime command environments exclude external tools through empty
PATH. QEMU-user results do not constitute physical ARM/RV hardware
validation or any Windows OS claim.

## Measured results

| Platform | Selected packages | Dependency declarations | Lock bytes | Range build | Reviewed replay |
|---|---:|---:|---:|---:|---:|
| x86-64 Linux | 12,002 | 24,002 | 1,824,526 | 44.567 s | 9.759 s |
| ARM64 Linux (QEMU) | 1,024 | 2,046 | 155,870 | 40.883 s | 15.838 s |
| RV64 Linux (QEMU) | 1,024 | 2,046 | 155,870 | 33.203 s | 13.871 s |

All generated applications print 1 and match their reviewed replay
bundles byte-for-byte. The prior x64 resolver refused the large input
after 17.137 s. All three targets accepted 511/512 alternate attempts
and refused 513, leaving no output or private stage. A direct old/new
4,096-package comparison produced the same complete lock and plan
(9.719 s old; 10.151 s new, measured under shared workload; no speedup
claim). The 72 interleaved/tagged small graph comparison cases produced
20 identical accepted locks/plans and 52 identical refusals compared to
the prior native resolver and default caolib. The 38 workspace graph
refusals per target and x64 SDK entry/canonical digest tests pass.
The x64 declared eight-object managed author/reviewed path also passes
with exact G1/G2 application output `4106ffff` and narrow-address
fixture `f306ffff`, including eight refusal checks. The matching
ARM64/RV64 isolated native fresh/reviewed object SDKs retain dependency
and CBL3 locks, select a new valid provider version (output 42 -> 43)
and refuse five invalid cases each. The old x64 Cao source is rebuilt
by the actual chunk coordinator and matches the baseline reference
byte-for-byte, as recorded in `rebuild.json`.
