# Linux x86-64 declared source-object capacity

The ordinary `CAO-OBJECT-WORKSPACE 1` producer no longer allocates exactly
eight provider-discovery rows. Its range author and reviewed replay share a
checked, growing vector; ordering is unchanged (package name, fragment
name). The actual CSP1 plan byte length determines the private read
allocation, with exact EOF, complete rows and the original SHA checks.
Source names use the shared full-decimal CSP1 naming convention. The driver
sized object paths, ABI lock paths, argument vectors, and cleanup by the
actual provider/plan count instead of the former eight/25 slots. Existing
CAO-COHORT 1 records remain identical at the old arity.

At the time of the ordinary-object capacity receipt, the independent archive
and DSO discovery paths retained eight-object quotas. Those quotas have since
been removed in the dedicated archive and declared-DSO capacity extensions.
The native linker retains
its separate effective payload (16 KiB), per-object snapshot (<32 KiB at that stage, [subsequently upgraded](../linux-x64-object-byte-capacity/README.md)),
target relocation, ABI, symbol, process argument, allocation and signed
plan byte count constraints. This is not an unlimited ELF linker.

The workspace SDK reconstruction now routes the larger workspace-build
source through the existing source-built stream compiler (as it already
does for replay and range). It no longer publishes an intermediate
`emit-workspace-build` executable; the native workspace driver remains
`cao-workspace-build`. The workspace catalogue is 23 files, one fewer
intermediate, and the linker catalogue remains 85. The old Cao compiler
can compile the new coordinator and build the new driver without C, then
the new coordinator rebuilds both from source.

The development test uses independent assembly fixtures to generate Cao
source emitters. The real workspace author discovers them through reachable
dependency packages, compiles them using native Cao under an empty PATH,
creates the individual locks and ordered approved cohort, and produces
an application that invokes every object on a live call chain. Reviewed
replay uses the second source-rebuilt SDK and compares every published
byte; an independent folded provider is a semantic oracle. Existing small
plans are compared against the previous generation; a valid ninth object
is accepted only in the upgraded generation. The actual 4, 8, 9, 17, 65, 129, 257 and 1,001 object builds run the live chain and match both explicit raw-object linking and an independent folded oracle. The 1,001-object test spans 127 selected packages, 1,002 CSP1 roles (65,135 bytes), 122,649 dependency-lock bytes and 130,499 cohort bytes; its plan contains 1000.cao and 1001.cao. Seven late/mixed/overwrite refusal cases also pass at 257 objects; all reviewed bundles are byte-identical. See the acceptance receipt for per-case results.

Run:
```sh
python verification/linux-x64-managed-object-capacity/verify.py OLD_WS NEW_WS_G1 NEW_WS_G2 LINK_ROOT
CAO_TEST_POSITIVE_ONLY=1 python verification/linux-x64-managed-object-capacity/verify.py OLD_WS NEW_WS_G1 NEW_WS_G2 LINK_ROOT 1001
```

For development, GNU as constructs independent fixture input bytes only;
it does not build the application or either native SDK generation.
