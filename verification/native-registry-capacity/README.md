# Approved native local package registry transactions

The separate authoring boundary used to reject more than 48 approved source
packages at the public SDK entry, the package registry command, and the nested
QEMU runner. Registry-build also copied its workspace through the 64 KiB
package metadata array, and the generated package directories used exactly
three decimal digits.

The argument vectors now allocate from the actual argument count, with checked
pointer-array arithmetic. The registry validates identities (exact package name
and version) and source argument paths through dynamically sized hash indexes;
hash matches only choose probe locations. Installed directory names retain the
old `pkg-000` through `pkg-999` spelling, then use the full decimal index.
The workspace is copied by chunks from an open regular file to the private
transaction before the actual native resolver validates and locks those bytes.
The package manifest and dependencies remain approval-digest pinned. The
complete bundle is published only by a no-replace directory rename. Failure
removes the private transaction, including already installed packages.

The public verbs and on-disk CAO-REGISTRY/CAO-DEPS-LOCK formats are unchanged.
Rebuild the affected native tools to use the expanded transaction. OS exec
argument size, address space, storage, pathname and existing resolver work
guards still apply. This does **not** remove the separate per-package
CAO-INDEX / CAO-PACKAGE / CAO-DEPS byte and row limits or the ordinary
source-use/ABI role limits. No new Win64 native registry support is claimed.

## Reproduction

Rebuild the appropriate native SDK from the repository's Cao sources (see
[SDK instructions](../workspace-replay/README-target.md)). For each target,
invoke the verification script with the rebuilt SDK directory:
```sh
python verification/native-registry-capacity/verify.py --target x64 --sdk /absolute/sdk --count 129 --output result.json
python verification/native-registry-capacity/verify.py --target x64 --sdk /absolute/sdk --count 1024 --output result-large.json
python verification/native-registry-capacity/verify.py --target arm64 --sdk /absolute/sdk --qemu-bin-dir /absolute/qemu/bin --count 1024 --output result-arm.json
```

The test authors each package using the fixed native `pack` entry point,
approves exact digests, requires every package in the workspace, creates the
registry only via the native transaction, verifies byte-exact installed
manifests and lock, compiles and executes a real two-fragment Cao application,
and reviews the bundled lock. It injects wrong approvals, duplicate sources
and identities, malformed approved metadata, missing dependency, invalid
workspace and occupied destination, including failure after more than 48
successful installs. All commands execute with an empty effective PATH.

## Acceptance

[Machine-readable results](results.json) cover native author/install/registry
transactions at 129 and 1,024 approved packages on all three Linux targets,
plus 4,096 on x64. The 1,024-package workspace, registry and lock are 79,834,
87,988 and 213,159 bytes respectively; all targets produce the exact same
lock and execute the same two-fragment application. The 4,096-package x64
workspace, registry and lock are 319,450, 355,252 and 852,135 bytes. A separate
1,024-install late duplicate case verifies cleanup across multiple directory
read batches for each target. Ten refusal cases per capacity run pass.

The actual x64 previous-to-new-to-next workspace SDK and compiler reproduce
24 exact products. ARM64/RISC-V64 each reproduce the ten native SDK helpers in
two incremental re-emissions, retain the unchanged previously accepted
compiler, and compile and execute a small native fixture. Seven complete
cross-compiler source blocks produce the four changed ARM/RV images exactly;
four matching-target compiler prefix samples are explicitly partial checks.
Existing native package author/install/transaction, source graph, x64 SDK
entry and managed object ABI regressions, and native ARM/RV standard-library
plus provider registries pass. ARM/RV execution is QEMU user mode, not physical
hardware; this release does not claim a new full compiler self-bootstrap there
or native Windows execution.
