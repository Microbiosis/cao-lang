# Linux x86-64 automatic DSO and declared cohort count

Raw `--shared` and SHA-pinned `--shared-pin` inputs take dynamic private
path and pointer vectors, with every file privately snapshotted before
discovery and the SHA check performed against the same snapshot. SONAME,
link name, ELF name, and used-provider flag storage follow actual DSO and
unresolved-reference counts. One DSO can supply many imports. Every
provider must supply at least one unique matched definition. Missing,
duplicate SONAME, ambiguous definition and wrong pinned digest remain
errors. The first-use order is preserved through an exact base-name index:
version-qualified requests share a hash bucket, then exact base and
version comparisons decide the match. Symbol-reference scratch is sized
from actual ET_REL symbol rows, replacing the 4,096-symbol and
65,536-relocation discovery quotas. Existing per-object section profile,
DSO loader metadata limits (e.g., 65,536 dynamic symbols and 2,048 version
definitions), 32 object-claim limit, format, OS and resource boundaries
remain independent.

The native explicit workspace accepts the same variable suffix; caolib
accepts both raw and SHA-pinned explicit shared libraries. Declared
`dso-*` role discovery, source staging, SONAME/path/digest rows and
combined cohort lock are dynamically sized, no eight-slot table.
Decimal filenames retain 0–7 spelling and use the complete decimal
index thereafter. The existing lock shapes, digest authentication, exact
reviewed replay, no-overwrite behavior and DSO match semantics remain
unchanged.

Independent fixtures test real ELF DSOs and actual applications through
all three routes (explicit symbol, automatic raw and pinned); results
are byte identical. The high-count automatic test exceeds 4,096 imports.
Declared sources include versioned high-index data with a GOT claim;
reviewed replay and archive+DSO combined-lock paths are separately tested.

Actual automatic imports 8, 9, 257, 1,025 and 4,097, with one and up to
257 genuine DSOs, all execute; exact GLOB_DAT names and DT_NEEDED count
verified by readelf. The largest result is 446,632 bytes. Native explicit
locked workspace and caolib raw and SHA-pin output are identical to the
explicit import route. The old eight imports/DSOs produce byte-identical
images; the old ninth fails. Four malformed automatic input categories
are rejected without publication. Declared 8, 9 and 33 dynamic libraries
execute with a versioned final high-index data GOT claim; 33 libraries
produce an exact 3,203-byte cohort lock and 4,038-byte dependency lock.
A separate 9-DSO + one archive case verifies CAO-COHORT4 and exact
reviewed replay. Tampered final role, DSO hash, DSO source and existing
destination checks pass. Older eight-library declared bundles reproduce
exactly; the prior builder rejects nine.

Six alternating identical eight-DSO pinned builds measured median
child CPU 0.203724 -> 0.194079 seconds and wall 0.206006 -> 0.196540
seconds; the 4,097-import / 257-DSO pinned build measured median
0.594916 child CPU seconds / 0.601842 wall seconds (three runs).
These are whole-link process measurements in the observed environment,
not a universal speedup. RSS was not measured independently.
