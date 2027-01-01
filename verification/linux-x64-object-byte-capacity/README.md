# Linux x86-64 ET_REL snapshot byte capacity

The native static prelinker now allocates descriptors for the actual
object count and creates one anonymous mapping per ordinary ELF input,
sized by the verified regular file's actual length. It checks complete
reads and EOF, then hashes the same private memory snapshot; pointers
into each mapping remain valid for the entire link. The SHA snapshot
writer uses 64-bit length accounting. The explicit DSO driver,
declared object workspace output check, and native archive reader use
the same SHA-256 bit-length representability bound; the former
32 KiB selected-object and 64 KiB archive-candidate byte quotas no
longer reject valid larger objects. Archive/member lengths, actual ELF
offsets, independent symbol and relocation table profiles, and system
resources remain checked. No lock or ABI format changes.

The test uses genuine GNU-as fixture inputs only. A nonallocated debug
region exceeds 1 MiB (also verified with 16 MiB); actual symbol/relocation tables and section
headers lie past the previous snapshot limit, but the loaded code/data
remain small and participate in four real cross-object calls. Both
native generations emit and lock the object from Cao source, then
author and re-run the reviewed workspace with exact output. Raw direct
and individual archive extraction produce the same executable. The
old 32767/32768-byte prelink snapshot and the old 65536/65537-byte
archive-candidate boundary are verified, along with truncated metadata,
late-byte digest mutation, FIFO, malformed dependency/cohort and output
collision. DSO and mixed archive workspaces use a separate wide
ET_REL helper, actual versioned function/data imports and exact raw/pin
oracles.

```
CAO_TEST_OBJECT_BYTES=1 CAO_TEST_OLD_LINK=/absolute/old/link python3 verification/linux-x64-managed-object-capacity/verify.py OLD_WORK G1 G2 LINK 4
CAO_TEST_OBJECT_BYTES=1 CAO_TEST_OBJECT_PAYLOAD=16777216 python3 verification/linux-x64-managed-object-capacity/verify.py G1 G1 G2 LINK 4
CAO_TEST_OBJECT_BYTES=1 python3 verification/workspace-replay/verify-x64-managed-dso.py G1 G2 LINK1 LINK2
CAO_TEST_OBJECT_BYTES=1 CAO_TEST_MIXED_ARCHIVE=1 python3 verification/workspace-replay/verify-x64-managed-dso.py G1 G2 LINK1 LINK2
```

The effective loaded provider payload (16 KiB with an independent
layout budget), symbol/relocation counts, section profiles, ABI and
host resources remain separate limits. This is a file snapshot capacity
upgrade, not a claim of unlimited provider machine code.

Actual independent objects of 1,049,568 and 16,778,208 bytes passed; the
larger had its symbol table at byte 16,777,320 and relocation table at
16,777,496. See [acceptance](acceptance.json) and [workspace catalogue](workspace-g2.sha256).
The complete dual 86-link and 23-workspace SDK gates passed, including
22,920 integer and 1,244 linear algebra comparisons.
