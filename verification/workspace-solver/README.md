# Native workspace candidate selection (Linux x86-64, ARM64, and RISC-V64)

Add `--native-solver /absolute/path/cao-workspace-solve` last, after
`--native-workspace /absolute/path/sdk`, to opt in for source-based
`deps-lock`, `deps-check`, `deps-build`, `deps-exe` or `deps-vendor`.
When emulating a target manager with QEMU, the absolute workspace runner
(`--native-lock-runner`) also launches the solver. The solver ELF target
must still match the manager. Special object routes are not supported.
It does not change the default manager behavior.

The Zig manager still reads the registry and manifests, applies pins and
export restrictions, orders candidates, creates version masks, checks the
result and drives locking and compilation. The source-rebuilt executable
selects versions, propagates constraints, backtracks, and rejects cycles.
This path does not silently fall back to Zig's search. Limits: 16 package
names, 32 eligible candidates, 100,000 search steps. The explicit profile
reads all eligible manifests up front, so malformed unrelated candidates
may stop the operation. This is not a self-hosted package manager.

## CDP1 protocol

The caller provides a bounded frame on stdin and closes it. All multi-byte
fields are little endian. Header: 4-byte `CDP1`, u8 slot count (1–16), u8
candidate count (1–32), u16 root slots (nonzero), u16 must-be-reachable use
slots. A use is not itself a dependency root. One candidate row follows per
candidate in descending preference for its owner: u8 owner slot, u16 required
slots, then one u32 mask of allowed candidate indices per slot. Inactive
dependencies require zero masks. Active dependencies with zero masks are
impossible, so that candidate can never win. Bits referring to wrong slots
or outside the declared range are rejected.

Success emits byte A7 then one candidate index per slot; FF means the slot
is unreachable. Failure emits nothing: status 1 invalid input, 2 no solution,
3 search budget exhausted. The output publishes no partial choice. Constraints
of selected versions are intersected; the first active unassigned slot is
tried in candidate order. A complete cyclic assignment is rejected and the
search continues. Counters and masks are bounded, not derived from allocations
of untrusted sizes.

The assembly and C are development references only. The native
workspace runner compiles the checked-in Cao emitter and runs it to reconstruct
the solver. `verify.py` and `workspace.py` are external test harnesses, not
part of the executable path.

For ARM64 and RISC-V64, the corresponding distribution Cao compiles
`source/runtime/linux-ARCH-workspace-solve.cao`; running that emitter
recreates the solver. With a matching QEMU executable and blank PATH,
the protocol harness can compare every answer and status to the x86-64
reference executable, while also using the independent exhaustive oracle:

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
