# Linux x86-64 explicit object capacity

The linked SDK used to stop at eight independent objects, with three parallel
descriptor tables and fixed argument arrays. The default caolib accepted only
two to four objects. The explicit workspace cohort also stored 21 snapshot
paths and 4096 bytes of lock text in fixed arrays.

* The native prelinker allocates one checked, actual-arity arena (336-byte
  descriptor and 32-KiB snapshot slot per input). All existing code, read-only,
  writable, BSS/common, symbol and relocation loops now use the same descriptor
  stride. Its fixed payload/scratch arena is separate. The scheduler and
  bound driver allocate their argument vectors by actual arity.
* The native explicit workspace routes build snapshot paths and CAO-COHORT 1
  digest records by actual count. Decimal N in the existing header permits
  more than one digit. Each input remains independently locked; the reviewed
  record is compared in bounded chunks with exact EOF. The old small locks
  retain the same bytes. The output transaction still refuses overwrite.
* caolib uses the many-object entry for more than four objects, and caches
  explicitly selected archive members by actual distinct archive path rather
  than four fixed slots.

The acceptance script builds 4, 8, 9, 17, 65, 129 and 257 independent
ELF objects with live cross-object calls, checks each output against an
independent folded fixture, and exercises fresh/reviewed direct, native
workspace and caolib builds. Its 257-object cohort record is 33,778 bytes.
The older direct 4/8 images and 8-object workspace lock are byte-exact;
an old 9-object invocation fails. An explicit 17-object imported function
changes the result on DSO replacement and matches the two-object oracle.
The fixed executable test executes 64 independently locked objects including
actual writable data and BSS; writable relocatable output is refused.

Run the script with an old SDK and a reconstructed candidate SDK:
```sh
python verification/linux-x64-direct-object-capacity/verify.py OLD_LINK NEW_LINK OLD_WORKSPACE NEW_WS_G1 NEW_WS_G2 OLD_CAOLIB
```
The last four parameters are optional (native workspace test needs the first
three of these, and manager parity also needs OLD_CAOLIB). The test harness
uses GNU as/ar/cc only to construct independent fixture inputs, never to link
the Cao application. The native outputs are reconstructed from the Cao source
emitters with the preceding and new compilers and an empty PATH. A same-input
eight-object timing and child resource sample is recorded, but it was collected
during concurrent regressions and is not evidence of a speed improvement.

Scope: process argument, allocation, 32-KiB per-object snapshot, 16-KiB
effective provider payload, relocation, symbol and ABI constraints remain.
Native archive selection/recursive closure, automatic pinned/unpinned DSO
discovery, and managed source-object discovery had their separate
eight-object limits in this release. The later [declared source-object upgrade](../linux-x64-managed-object-capacity/README.md) removes the plain managed limit; automatic mixed archive/DSO discovery remains bounded. Explicit caolib archive member selection is not
recursive archive discovery; explicit dynamic imports still have eight import
slots. This is not unrestricted ELF linking or an unlimited object count.

Two old harness mismatches were resolved: the standalone link catalogue
does not own the workspace registry tool (the combined suite uses the
same-generation workspace profile), and the explicit postlink versus
integrated import builder can have different layouts even on the previous
release. The dynamic suite now checks byte-exact reruns of each route,
ELF load permissions, actual identical outputs on library replacement,
missing library/symbol refusals and no-overwrite. Old/new integrated images
are independently compared in the capacity test.
