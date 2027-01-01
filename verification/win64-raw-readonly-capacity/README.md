# Unified raw Win64 COFF parser

The native Win64 toolchain now routes ordinary AMD64 COFF through one
canonical parser, regardless of whether it has writable sections. The
prior production assembly parser for CWP1 is no longer linked into the
Windows tools; its non-Windows branch remains an independent historical
development reference. The same win_coff_parse validates the exact
immutable COFF snapshot and emits either CWP1 or CWP2. No application
source, ABI, carrier, or CWB3 migration is required.

- Allocate symbol state and an exact sorted name index using validated
  18-byte row counts, preserving principal/auxiliary source row indices.
- Bound strings by the actual U32 extent, not 4096 bytes; reject
  duplicates even at distinct string offsets.
- Validate the ordinary U16 relocation count, offsets, width, addends,
  target row and non-overlap before writing a carrier. Read-only two
  section layout retains its established restriction to .text relocations.
- No fixed 1 MiB object snapshot quota. CWP1 loaded text still has
  the previous 1,048,516-byte single-section limit; mixed raw sections
  retain 65,534 bytes/section. These are deliberately distinct from input
  symbol/storage capacity. The standalone CWP1 PE reader's bounded
  input, CMX image/section limits, extended relocation count, imports
  and ASLR profile are not changed in this release.

The independent oracle in verify.py constructs both .text-only and
.text/.rdata inputs, executes every tested high-row relocation, and
compares every displacement and the full CWP1 carrier. It checks the
63/64/65, 255/256/257, and 4095/4096/4097 historical thresholds; the largest
two-section object is 1,343,674 bytes with 16,388 rows, 983,044 string
bytes and 4,096 live relocations to row 16,387. Separately, 10,000 live
REL32 sites execute in each profile, a 1,048,577-byte string table is
accepted, and a 1,048,516-byte .text body
is executed with total object size 1,048,598 bytes. Managed fresh,
reviewed and replay verify exact bytes and reject tampered input.
Fourteen malformed/resource error categories verify no partial carrier.
The optional exact earlier toolchain confirms old boundary rejection
and byte-identical accepted output.

acceptance.json records the prior-versus-new check; sdk-rebuild.json
records two generations rebuilt from Cao byte-emitter sources with empty
PATH and the full Win64 ABI fixture suite. Linux, ARM64 and RISC-V64
regression evidence is separate. The C development reference generator
is not an SDK runtime dependency. Linux Win64 ABI fixture execution is
not Windows OS validation; ARM64/RISC-V64 QEMU execution is not physical
hardware acceptance.
