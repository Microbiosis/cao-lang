# Linux x86-64 declared static archive discovery capacity

The reachable package graph supplies lexically ordered `obj-*` and
`arc-*` source roles. The native range author and locked replay allocate
ordinary and archive discovery vectors based on the real number of roles.
They retain the independent DSO/mixed-DSO caps in either discovery order.
CSP1 uses the existing decimal snapshot names, including names beyond 999.

The managed driver builds each pinned source emitter into a private
snapshot and passes the actual explicit object paths and archive paths
as separate arguments to the internal `--closure-static-list` native
archive interface. This avoids concatenating paths into one fixed-size
selector. Static closure membership, output paths, object locks and
rollback are allocated from the actual selected count. The result is a
canonical decimal count. The archive helper retains the existing legacy
single-digit bounded modes and the independently bounded DSO mode.
CAO-COHORT 3 retains the same format with decimal N and M (objects and
archives); older small records stay byte-identical. Every full archive
digest is still bound to the approved cohort, including unused members.

The actual ELF limits, per-archive emitter compiler resource limits, ABI,
individual object snapshots, provider payload, pathname and process
argument resources remain independent. This is not arbitrary ELF or
unbounded memory; no new compiler-specific instruction was added.

Reproduce:
```sh
python verification/linux-x64-managed-archive-capacity/verify.py OLD_WS NEW_WS_G1 NEW_WS_G2 LINK_ROOT OLD_LINK
CAO_MANAGED_ARCHIVE_LARGE=1 python verification/linux-x64-managed-archive-capacity/verify.py OLD_WS NEW_WS_G1 NEW_WS_G2 LINK_ROOT OLD_LINK
```
The fixtures independently assemble ET_REL inputs and archive them only
during test construction; the actual native workflow uses only the
source-rebuilt Cao tools under an empty PATH. Each program invokes a
live cross-object chain, compares against a raw-object link oracle and
checks byte-exact reviewed replay. The former valid eight-object lock is
compared to the previous source-rebuilt driver. Old valid ninth and
single-archive large closures are expected to be refused.

Actual source-rebuilt results: 4, 8, 9, 17, 129 and 1,001 declared
archive files with live selected objects, a single archive selecting 13
objects, and 33 explicit ordinary objects + 32 archive objects (65 total).
The 1,001-archive case crosses the old count and three-digit snapshot
boundary: 127 reachable packages, 1,002 plan roles (65,140 bytes),
120,395 dependency-lock bytes and 195,569 approved-cohort bytes. Its
actual output is 29 06 ff ff. Old valid eight-object input and cohort
bytes agree exactly; the former valid ninth and single 13-object archive
are refused by the previous generation. All reviewed bundles agree with
their raw-object oracle, and five late lock/digest/source/overwrite/mixed
DSO failure cases are refused. The 86 link and 23 workspace products
rebuild identically under two generations. All other ELF and runtime
boundaries remain as documented. The same-eight-archive timing sample
was collected during concurrent regressions and is not a speed claim.
