# Native workspace candidate selection (Linux x86-64, ARM64, and RISC-V64)

Add `--native-solver /absolute/path/cao-workspace-solve` after
`--native-workspace /absolute/path/sdk` and its optional runner (before any
optional `--native-registry`), to opt in for source-based
`deps-lock`, `deps-check`, `deps-build`, `deps-exe` or `deps-vendor`.
When emulating a target manager with QEMU, the absolute workspace runner
(`--native-lock-runner`) also launches the solver. The solver ELF target
must still match the manager. Special object routes are not supported.
It does not change the default manager behavior.

The Zig manager still reads the registry and manifests, applies pins and
export restrictions, orders candidates, creates sparse version-eligibility
lists, checks the result and drives locking and compilation. The source-rebuilt executable independently
selects versions, propagates constraints, backtracks, and rejects cycles.
This path does not silently fall back to Zig's search. CDP2 removes the
16-name and 32-candidate fixed bitmask ceilings. A minimum-slot index removes repeated whole-slot scans. The former
100,000 search-step ceiling is replaced with 512 genuine alternate
candidate attempts; actual address-space/allocation and u32 index
representation limits remain. The explicit profile reads every eligible
manifest up front, so malformed unrelated candidates may stop operation.
This is not a self-hosted package manager.

## CDP2 protocol

The caller supplies the complete frame on stdin and closes it. All
multi-byte fields are unsigned little-endian u32. The header is
`CDP2`, slot count n, candidate count m, root slot count r, required use
slot count u. n, m and r must be nonzero; r and u cannot exceed n.
Then follow r strictly increasing root indices, u strictly increasing use
indices, and n candidate-group counts whose sum is m. Groups are in slot
order, with candidate indices in preference order within each group.
A use does not become an independent dependency root.

There are m candidate rows, each containing a dependency requirement
count and that many records of (target slot, allowed-index count,
strictly increasing absolute candidate indices). Every listed index must
belong to the declared target group. An empty allowed list is an
impossible requirement, so that candidate cannot win. Multiple
requirements for the same slot are intersected. Exact EOF is required:
extra bytes, truncated rows, out-of-range fields and inconsistent counts
are rejected. The input buffer grows by actual bytes read; minimum record
sizes are verified before allocation, so an untrusted count cannot request
a large array from a small frame.

The search uses a dynamically allocated explicit decision stack, active
reference counts, exclusion counts for every candidate and available
counts per slot. Applying a candidate increments constraint exclusions;
backtracking reverses exactly those changes. It tries the first active
unassigned slot in candidate preference order, using a point-updated
minimum tree and an exact count of invalid active slots. The first
eligible candidate in each decision frame is free; a second or later
eligible candidate costs one retry. Deterministic descent, unwind and
blocked candidates do not count. The 513th alternate attempt fails. A complete assignment
must cover every required use, and an independent Kahn walk rejects cyclic
closures. Memory scales with actual rows, allowed indices and selected
slots, rather than an n × m bitmask matrix or recursion depth.

Success emits A7 followed by n little-endian u32 indices, FFFFFFFF for
unreachable slots. Invalid input, unsatisfiable search, exhausted budget
and allocation failure emit no choice: exit 1 malformed input/I/O, 2 no
solution, 3 alternate-candidate budget exhausted, 4 allocation/resource failure. A
write error can interrupt a receipt; the manager rejects nonzero status
and incomplete output.
The manager checks an exact ordinary-file receipt of 1+4n bytes, candidate
ownership, reachability from roots, all original version constraints,
required exports and the graph gate. It never silently falls back to Zig.

CDP2 deliberately replaces CDP1 (old executables reject the new input;
rebuild the matching solver and manager together). The disk CAO-DEPS-LOCK 1
format and version preference are unchanged; existing locks need no migration.
The development reference is `source/runtime/linux-workspace-solve.reference.c`.
`verification/workspace-solver/build-reference.sh ZIG OUT` regenerates the
architecture-specific Cao byte emitters. The SDK rebuild uses the Cao
emitter to recreate the freestanding executable, not Zig/C/assembly or a
host interpreter at runtime. This remains the established byte-emitter
architecture, not an algorithm written in high-level Cao syntax.

For ARM64 and RISC-V64, the corresponding distribution Cao compiles
`source/runtime/linux-ARCH-workspace-solve.cao`; running that emitter
recreates the solver. With a matching QEMU executable and blank PATH,
the protocol harness can compare every answer and status to the x86-64
CDP2 executable, while also using the independent exhaustive oracle:

    python3 verification/workspace-solver/verify.py /abs/cao-workspace-solve /abs/qemu-ARCH /abs/x64-solver

The existing `workspace.py` test accepts `--runner /abs/qemu-ARCH` and
`--wrong-solver /abs/x64-solver` when validating an emulated target caolib.
caolib's orchestration still comes from Zig, not from the native solver.

To validate both Linux target managers with source-reconstructed registry and
solver tools, run:

```text
python verification/workspace-solver/verify-reconstructed-manager.py QEMU_DIR WORKSPACE_SDK REBUILT_TOOLS G2_DIR
```

Name the outputs `cao-workspace-{registry,solve}-{arm64,riscv64}` in
`REBUILT_TOOLS`, using each target's `cao-sdk-rebuild` on
`source/runtime/linux-TARGET-workspace-{registry,solve}.cao` and its G2.
The workspace SDK must supply the matching compiler, native workspace
profile, and locked-lib fixture. The verifier checks that both managers
actually use the reconstructed inputs when solving, locking and building
source applications. It is not a rebuild of the Zig manager itself.

Capacity verification and machine receipts: [native solver capacity](../native-solver-capacity/README.md).
