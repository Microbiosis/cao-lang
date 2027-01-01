# Linux x86-64: four individually locked objects

`verification/four-object-large/verify.sh` verifies both native emission modes.
Their common arguments are:

```
cao-two-object MODE ABSOLUTE_SDK SOURCE SOURCE_BIND ABI ABI_LOCK \
  A A_LOCK B B_LOCK C C_LOCK D D_LOCK ENTRY > OUTPUT
```

- `--locked-rel-four` emits an ELF64 relocatable object with one exported
  entry and no pending relocations.
- `--locked-exec-four` directly emits a freestanding Linux ELF64 executable:
  the locked, resolved export is the **process entry** (Linux initial stack,
  no caller or return address). The caller must supply a suitable entry that
  terminates explicitly, and set execute permissions on the result (stdout).
  This mode is not the normal compiler's application/library entry point and
  does not call a library provider as a function. No interpreter, external
  linker or previous text carrier is involved. Its writable stack is
  nonexecutable. Code maps RX; read-only data maps R-- on its own page.
  Without read-only data, only the RX load segment is emitted.

Both modes check the source binding, the ABI lock, each individual object
lock, and symbol/relocation constraints before writing output. Standalone ET_REL and ET_EXEC use the actual checked layout, not a fixed packed-byte counter. The formal two-, three-, four- and many-object application driver and package manager consume a synthetic binary ET_REL; the former provider transaction 1 MiB limit has also been removed; raw object and provider frame lengths use checked U32 representation. The separate
multi-object-large suite verifies two and three objects through both public entries.
The freestanding ET_EXEC path now allocates file-backed payload, relocation claims and output independently by actual size; checked layout and the fixed low-half canonical virtual address range govern the image rather than the old 16 KiB budget. BSS/COMMON consume no file bytes; each relocation must fit its actual encoded width. Neither mode supports arbitrary ELF or dynamic linking; ET_EXEC does support separate writable storage. The normal application build uses merged RX provider storage for ordinary code/RO; when writable storage is present the supervisor also constructs distinct R-- and RW- loads.

The verification uses GNU as only to make independent test objects and GNU ld
only as an oracle for ET_REL. The ET_EXEC path runs under an empty effective
PATH from linking through execution. It exercises cross-object calls and a
read-only constant beyond offset 255, a nonzero entry offset, both old ET_REL and freestanding boundaries and loaded bytes beyond 1 MiB, deterministic emission, stale-lock refusal, and unresolved symbols.
