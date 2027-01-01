# Linux x86-64 explicit static archive capacity

The archive extractor no longer reserves a fixed 8 MiB byte arena, eight
archive identities, 4,096 candidates/records, 256 strong-reference work
counter or eight explicit closure slots. It reads each actual regular file
once into a checked growing private mapping with exact EOF verification,
uses actual archive identity and validated ELF member tables, and tracks
the chosen closure with a vector and membership map. Existing offsets stay
valid across mapping growth. A header size is checked against the real
file extent, and a malformed, duplicate, unresolved or ambiguous archive
is refused. No archive index is trusted as a symbol definition.

The explicit `--closure N` protocol accepts canonical decimal N and emits
`archive-0.o`, ..., `archive-N-1.o` (the previous small names are preserved).
The explicit native bound-many driver and workspace author/reviewed
cohort use the actual slot count and decimal temporary names, including
rollback of late failed outputs. The combined selector is sized by
the actual argument, not the former 4 KiB aggregate string. Old small
combination locks and extracted object bytes stay unchanged. The native
driver can also select separate `ar:` or `ar-symbol:` inputs at larger
explicit arities. The full archive snapshot is not a new cohort lock:
the individually locked and extracted object bytes remain the authority.

The independent **managed automatic** archive/mixed dynamic and DSO
protocols retain their existing eight-object and eight archive slots.
The old automatic extractor still returns one digit for these consumers.
This earlier change did not widen individual candidate ELF (≤64 KiB) or actual
selected linker snapshot (<32 KiB); [the later object byte capacity](../linux-x64-object-byte-capacity/README.md) removes those fixed file-size quotas. Provider payload (16 KiB), ELF/ABI,
process argument, path-component, allocation and representational limits.
Actual available memory constrains the private archive snapshots.

The archive and larger native bound driver are reconstructed from Cao
source, using the existing source-built streaming emitter for the bound
driver. The link SDK no longer includes an intermediate `emit-bound-two`
file and now includes the stream compiler and its emitter (86 products);
the independent workspace SDK has 23 products. No C/assembler/linker
is used during SDK reconstruction or runtime linking; developer C
references and the GNU assembler are only fixture and byte oracle inputs.

Reproduce:
```sh
python verification/linux-x64-static-archive-capacity/verify.py OLD_LINK NEW_LINK OLD_WORKSPACE NEW_WS_G1 NEW_WS_G2
CAO_ARCHIVE_LARGE=1 python verification/linux-x64-static-archive-capacity/verify.py OLD_LINK NEW_LINK OLD_WORKSPACE NEW_WS_G1 NEW_WS_G2
```

The independent fixture chains all selected provider objects through
actual runtime calls, distributes the same chain across distinct
archives, reverses path order and compares each with raw linking.
It also validates large candidate and byte snapshots, old-generation
boundaries, precise reviewed locks, late failures and cleanup.

Actual source-built runs selected 4, 8, 9, 17, 65, 129, 257 and 1,001 live objects through the public static native and approved workspace entry points. The 1,001-archive selector was 42,071 bytes and the reviewed cohort was 130,499 bytes; the application output was 29 06 ff ff. Valid 4,104-record and 9,611,040-byte archives also ran the same native program, crossing the two independent prior input boundaries. Old valid eight-object bundles remained exact. Invalid arity, late malformed/duplicate/ambiguous archive, missing dependency, late object lock, output collision, approved-cohort mutation and allocation refusals remained closed. A same-four-archive timing sample is included as a measurement, not evidence of a universal speedup.
