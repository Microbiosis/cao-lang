# Declared native DSO and mixed archive object capacity

The source workspace range author and reviewed replay share actual-sized
ordinary and archive discovery vectors; a DSO no longer imposes an
unrelated quota of eight static objects or archives. The native build
driver uses the decimal CSP1 path for every DSO source (including ordinal
1000 and above). CAO-COHORT 2 and 4 write canonical decimal object and
archive counts, preserving the previous bytes for old single-digit records.
The internal `--closure-dynamic-list` archiver allocates from actual
member count, preserving highest-ranked unique static definitions, order,
and the requirement that unresolved demands are accepted only by subsequent
DSO discovery and relocation. Legacy short archive commands retain their
old bounds. The dynamic writer retains its independent eight-import and
eight-DSO limits and all ELF/ABI/loader checks. The file-size caps retained in this earlier release are removed by the subsequent [explicit](../linux-x64-dso-byte-capacity/README.md) and [declared](../linux-x64-declared-dso-byte-capacity/README.md) capacity releases.

The full independent fixture reaches 1,001 ordinary selected objects,
two sectionless DSOs, and 128 reachable source packages, with 1,004
CSP1 rows (65,270 bytes including group marker), 120,677-byte dependency
lock, and 130,671-byte cohort receipt. The mixed fixture selects 129
objects (65 ordinary source objects and 64 separate source archives).
Real versioned function and data dependencies, raw pinned native-link
oracle, G1 author and G2 reviewed replay outputs match byte for byte.
The old eight-object direct and mixed bundle bytes match, and the old
nine-object ordinary and archive-only author refuses. Five late invalid
input cases fail without publication.

```
python3 verification/linux-x64-managed-dso-capacity/verify.py OLD_WORK G1 G2 LINK1 LINK2 OLD_LINK
CAO_DSO_LARGE=1 python3 verification/linux-x64-managed-dso-capacity/verify.py OLD_WORK G1 G2 LINK1 LINK2 OLD_LINK
```

The fixture uses external assembly and archive tools only to construct
independent inputs, not in the native build or replay. The cumulative
workspace gate uses the 17-object ordinary and mixed cases. See
[acceptance.json](acceptance.json) and [workspace-g2.sha256](workspace-g2.sha256).
