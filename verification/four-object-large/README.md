# Linux x86-64: four individually locked objects, up to 4 KiB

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
  nonexecutable; code and read-only data share a single RX mapping.

Both modes check the source binding, the ABI lock, each individual object
lock, and symbol/relocation constraints before writing output. The 4096-byte
limit counts the merged code, read-only data, and padding, not ELF overhead.
The formal four-object application driver and package manager consume the
ET_REL output directly. Two- and three-object paths retain the 255-byte cap.
Neither mode supports arbitrary ELF,
writable data, or dynamic linking.

The verification uses GNU as only to make independent test objects and GNU ld
only as an oracle for ET_REL. The ET_EXEC path runs under an empty effective
PATH from linking through execution. It exercises cross-object calls and a
read-only constant beyond offset 255, a nonzero entry offset, exact-limit
behavior, deterministic emission, stale-lock refusal, and unresolved symbols.
