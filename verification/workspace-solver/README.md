# Native workspace candidate selection (Linux x86-64)

Add `--native-solver /absolute/path/cao-workspace-solve` last, after
`--native-workspace /absolute/path/sdk`, to opt in for source-based
`deps-lock`, `deps-check`, `deps-build`, `deps-exe` or `deps-vendor`.
It does not support a QEMU runner, other hosts, or special object routes.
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

The assembly is an instruction-level development reference only. The native
workspace runner compiles the checked-in Cao emitter and runs it to reconstruct
the solver. `verify.py` and `workspace.py` are external test harnesses, not
part of the executable path.
