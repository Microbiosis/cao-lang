# Explicit x86-64 ELF DSO byte capacity

The ordinary raw and SHA-pinned dynamic discovery routes, including native
explicitly locked object workspaces, no longer reject a DSO at 16 MiB or
0xffffff bytes. The native driver checks a regular file, uses a private
snapshot and exact byte count, then parses an anonymous mapping sized to
the snapshot and checks EOF. The mapping is released before another ELF
is read. Parser fields remain range-checked; imported names and versions
are copied before the mapping is released. The shared snapshot bound is
the SHA-256 64-bit bit-length representation, and available storage and
virtual memory still constrain actual files. No source/lock syntax or ABI
change is required; use a matching SDK.

The fixture uses two sectionless DSOs and three independent live ET_REL
objects. A file-backed 16 MiB payload forces the actual imported writable
data and dynamic metadata past the previous file boundary. The executable
must read **and write** that data, call all eight imports including the
non-default GNU version, and produce the same bytes as the small fixture.
Raw, pinned and native locked-workspace outputs are compared byte for
byte; pinned hash is independently checked against sha256sum. The old
0xffffff and 0x1000000 byte boundaries are exercised separately. Late
byte tampering, truncated PT_LOAD, FIFO input and output collision must
fail, with the existing output preserved.

```
CAO_TEST_DSO_BYTES=1 bash verification/dynamic-versioned/verify-many.sh G1 G2 LINK1 LINK2
CAO_TEST_DSO_BYTES=1 CAO_TEST_OLD_LINK=/absolute/prior/root bash verification/dynamic-versioned/verify-many.sh G1 G2 LINK1 LINK2
```

External C/assembler tools produce fixture inputs only; native build and
execution use an empty PATH. The full workspace gate includes this fixture.
The declared `dso-*` source emitter output still has its independent
0xffffff-byte header cap in this release; the subsequent [declared source capacity](../linux-x64-declared-dso-byte-capacity/README.md) release lifts it. Eight final
imports, eight DSOs, ELF table/profile sizes and independent ET_REL and
linker payload constraints remain. The host loader still selects the
runtime DSO by SONAME; a build-time digest is not a runtime integrity lock.

Observed 16,791,040-byte DSO, imported data at file offset 16,789,504;
[acceptance receipt](acceptance.json) records the actual fixture and dual-generation
regressions. The complete 86-file link and 23-file workspace profiles passed,
including 22,920 integer and 1,244 linear algebra comparisons.
