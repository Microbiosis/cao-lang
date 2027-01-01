# Declared source DSO file capacity

The native Linux x86-64 object workspace driver no longer limits a
`dso-*` source's emitted ELF shared object to 0xffffff bytes. It validates
the regular output's actual positive length and ELF header, and uses the
same SHA-256 64-bit bit-length representability boundary as
the ordinary DSO driver. Independently, the native identity probe checks
the loader-view metadata, the cohort hashes the exact emitted bytes, and
the native `--shared-pin` link path reads the verified private snapshot.
ET_REL output retained its independent 32768-byte bound in that release; [the subsequent object snapshot capacity extension](../linux-x64-object-byte-capacity/README.md) removes it. The eight final
imports, eight DSOs, ELF structure limits and system resources still
apply. No lock format, ABI or Cao16 change is required.

The verification fixture compiles genuine Cao source that emits the
shared library: nested, balanced base-64 byte-counter loops compress long
zero runs only in the fixture source, not in the resulting ELF. The
produced DSO is byte-for-byte compared with an independently assembled
ELF. A real file-backed 16 MiB region precedes the actual imported data
and dynamic metadata; the app calls two functions including a non-default
GNU version and reads the data after the former ceiling. The newer
package changes only the late imported data and the approved old
generation must replay exactly. The fixture also tests the prior
0xffffff-byte boundary and first rejected byte, the explicit raw pinned
link oracle, malformed output, stale locks, duplicate SONAME, too many
DSOs and no-overwrite behavior.

```
CAO_TEST_DSO_SOURCE_BYTES=1 python3 verification/workspace-replay/verify-x64-managed-dso.py G1 G2 LINK1 LINK2
CAO_TEST_DSO_SOURCE_BYTES=1 CAO_TEST_OLD_WORKSPACE=/absolute/old/sdk python3 verification/workspace-replay/verify-x64-managed-dso.py G1 G2 LINK1 LINK2
CAO_TEST_DSO_SOURCE_BYTES=1 CAO_TEST_MIXED_ARCHIVE=1 python3 verification/workspace-replay/verify-x64-managed-dso.py G1 G2 LINK1 LINK2
```

The independent assembler constructs the test input only, while the
native pipeline compiles the actual Cao source, emits the DSO to a real
file, verifies and links it with an empty PATH. The test executes the
application using its own emitted libraries.

The observed native source emission was 20,174 Cao source bytes → 16,782,032
DSO bytes with live data at file offset 16,781,312. Ordinary and mixed
archive outputs were verified in independently reconstructed generations.
See [acceptance.json](acceptance.json) and the new [workspace catalogue](workspace-g2.sha256).
The complete 86-link/23-workspace SDK gates passed, including 22,920
integer and 1,244 linear algebra comparisons.
