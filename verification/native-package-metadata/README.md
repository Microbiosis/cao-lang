# Linux native per-package metadata capacity

The native pack/install and registry authoring path previously shared a fixed
64 KiB metadata array and 128 file/effect/require rows. Exact/range/reviewed
workspace consumers independently duplicated the manifest limits.

The pack/install path now streams each approved file into its own private
snapshot, hashes that snapshot, and reads its metadata using the exact
regular-file table reader. An identity index is sized from actual LF rows
and validates exact (kind, name) keys; the installed entries are retained in
their original order for transaction cleanup, and effects are looked up by
identity with one declaration per file. Dependency requirements are parsed
without a fixed row quota. Native registry construction reads the installed
manifest dynamically. Exact and range use a common dynamic manifest reader;
reviewed replay/discovery validates the same identity grammar using the same
index. Each temporary table is released after use. No on-disk format or
public verb changes.

This is the Linux standalone native SDK path. The separate Zig caolib
manager and Win64 native resolver still have independent metadata limits.
Ordinary explicit source uses, object/ABI layouts, identifier lengths,
resource/representation and solver work guards are also independent.
ARM/RV acceptance is matching QEMU user mode, not a hardware or Windows test.

## Reproduction
Rebuild the SDK per [native SDK documentation](../workspace-replay/README-target.md).
Use an SDK directory containing the native pack, install, resolver, replay
and compiler tools.

```sh
python verification/native-package-metadata/verify.py --target x64 --sdk /absolute/sdk --count 1024 --requirements 1024 --output result.json
python verification/native-package-metadata/verify.py --target arm64 --sdk /absolute/sdk --qemu-bin-dir /absolute/qemu/bin --count 1024 --requirements 1024 --output result-arm.json
```

The test creates actual source entries over the old 64 KiB index and
manifest boundaries, mixed file kinds and a valid same-name/different-kind
pair, actual dependency packages, and matching approved effects. It authors,
installs and registers all inputs using the native entry, checks byte-exact
installed contents, builds via range and exact resolution, executes the
first and late selected fragments and compares reviewed replay. Negatives
include late duplicate identities, malformed/truncated metadata, duplicate
and unknown effects, wrong file/manifest/dependency digests and direct
resolver/replay rejection. All child commands run with no effective PATH.

## Acceptance

The [machine-readable result](results.json) records actual 130/129 file and
dependency cases, and 1,025 file/effect entries plus 1,024 dependency
requirements on all three Linux targets. The latter native authoring index,
manifest, dependency metadata and lock are respectively 77,247, 143,947,
163,251 and 148,000 bytes. All three produce the same lock, replay exactly,
and the application prints 2. x64 G1 additionally verifies 4,097 file/effect
entries, 575,051-byte manifest and 416,179-byte dependencies. Fourteen
refusal cases per run pass. x64 G1 and G2 contain 24 byte-identical workspace
SDK/compiler products. ARM/RV each re-emit ten native tools in two
incremental generations, retain the unchanged accepted compiler, and
compile/run the small fixture; 19 full cross-compiler blocks reproduce six
changed images, and six matching-target compiler prefix tests are partial.
Native package, workspace, source graph and actual standard/third-party ABI
regressions pass. No new full ARM/RV compiler bootstrap or Windows runtime
claim is made.
