# Linux x86-64 ordinary bound provider loaded payload

The raw prelinker no longer accumulates a duplicate packed-byte budget, or
checks 16 KiB per writable section or tentative COMMON symbol. Its layout,
arithmetic, exact object locks, and relocation width checks remain in force.
Standalone ET_REL/ET_EXEC allocate from actual validated extents. Ordinary
BOUNDWR1's full synthetic ELF is fed into the existing native provider stages;
at that milestone their raw object transaction supported up to 1,048,576 bytes, including
the 544-byte synthetic ELF prefix. The supervisor trims the exact trailer and
checks the same profile instead of maintaining a second 30,000/24,574 byte
limit. The normal image still checks its independently representable app/table,
section/relocation, and ABI boundaries. This change removes the 16 KiB quota
without claiming that the 1 MiB downstream protocol is unbounded.

The raw and public builds execute in empty PATH. GNU as creates test objects,
not runtime tools. Real loaded code and read-only data are independently
locked; the lower-level provider relayout, explicit two/three/four, managed
workspace, static archive, and DSO paths preserve exact bytes. Wide RW and BSS
fixtures exercise actual mutable storage and initialized relative pointers.
The old bound fails above 16384; the new formal path can execute at
1,048,032 bytes of payload (1 MiB with the header); the next byte failed safely at that milestone. The later [dynamic provider transaction](../linux-x64-provider-transaction-capacity/README.md) removes that independent quota.
