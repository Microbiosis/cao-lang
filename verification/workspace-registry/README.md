# Native registry preflight on Linux x64, ARM64 and RISC-V64

The three Linux registry executables share the same standard-input protocol and
freestanding development reference. A `CAO-REGISTRY<TAB>1` frame produces typed SemVer records
and an A9 receipt. A CAC1 frame produces typed constraints and an AA receipt.
The entire input is validated before any records are written. The input grows
with the actual stream, and registry candidates and exact identity/path indices
are allocated from the actual complete row count. The former 64 KiB/128 registry
limits are removed; CAC1 still permits at most 128 constraints. Version fields
remain at most 64 bytes and paths 192 bytes. Duplicate entries/paths, ambiguous
path components and malformed tags are refused. See [capacity acceptance](../caolib-registry-capacity/README.md).

Run from a checkout with an existing Linux workspace acceptance bundle and
QEMU user-mode binaries:

    bash verification/workspace-registry/verify-armrv.sh /absolute/bundle /absolute/qemu-bin

On each target, the distribution Cao compiler builds the matching `.cao`
emitter in empty PATH. Its bytes must match the checked-in executable. The
test runs the full registry/constraint suite against the rebuilt helper,
compares the receipts to the x86-64 helper for a tagged workspace, and
compiles and runs the canonical source from host caolib with the target
Cao compiler. Host caolib only accepts a registry process matching the manager architecture. The application must print `*`.

This migrates registry and constraint preflight, not the entire package
manager. The integration harness uses host caolib and QEMU; it is not
target-only SDK or physical-device acceptance. The freestanding C reference
is for development, not for rebuilding or executing the Cao emitters.

## Target manager acceptance

The revised caolib source can run this tool directly when both binaries
are built for ARM64 or for RISC-V64. With user-mode QEMU, pass the existing
absolute workspace runner for child execution; the ELF target must still
match caolib. To reproduce with the three caolib binaries in the release
bundle's bin directory:

    bash verification/workspace-registry/verify-target-manager.sh /absolute/bundle /absolute/bundle/bin /absolute/qemu-bin

The test locks a tagged, effect-checked workspace with target caolib, checks
exact lock parity with x86-64, builds and runs the app, rejects wrong target,
malformed registry, occupied output and an outdated lock, then relocks and
verifies the changed program. caolib binaries are compiled by Zig for this
stage; they are not the result of Cao self-reconstruction.
