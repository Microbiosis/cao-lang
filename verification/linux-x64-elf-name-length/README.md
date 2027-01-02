# Static inter-object ELF symbol-name length

The Linux x86-64 prelinker no longer rejects private ELF names beyond
63 bytes in COMMON collection, relocation-name validation, or
cross-object definition lookup. Every reference must terminate within
the corresponding validated string table. Each definition comparison
stops at a difference or at an exact NUL match and cannot read past its
own table. Existing COMMON hash buckets still require exact byte
equality; first-seen layout and strong/common/weak precedence remain.

Eight independent four-object GNU as fixtures use six real ELF names
each, of lengths 63, 64, 65, 127, 128, 1,024, 8,192 and 65,536.
The names share all but their final byte; actual function, readonly
data, weak function and merged COMMON relocations distinguish them.
The largest input cohort is 790,248 bytes. The native SDK and caolib
execute all images, byte-identical both across name lengths and
between entry points; all return 0c06ffff. Old SDK accepts 63 bytes
and rejects larger names. Six separately re-locked malformed inputs
are refused without an output (missing NUL, out-of-range names and
same-prefix wrong-suffix definition).

The source is regenerated as a Cao emitter and rebuilt from two
previous SDK generations with empty PATH, matching byte-for-byte.
This changes neither public ABI/locks nor the exported entry profile,
which remains limited by the separate provider frame and ABI record.
Dynamic import, SONAME, version names, archive discovery and raw
single-provider name fields are distinct paths; no claim is made
that their limits are removed.
