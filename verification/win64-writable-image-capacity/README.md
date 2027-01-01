# Dynamic raw writable COFF / fixed CWP2 PE image

The shared raw COFF parser no longer imposes a 65,534-byte limit on
ordinary .text, .rdata, .data or .bss. Both raw providers and independent
CWP2 carrier-to-PE inputs now validate the layout using the same checked
64-bit arithmetic before narrowing. The full aligned image, including
header RVAs, RX stub, initialized data and BSS, must fit the existing
signed 2 GiB code model; the file extent must fit the PE U32
representation. Signed relocations, full frame extent, and entry offset
are validated; initialized bytes are separated from BSS, which remains
zero-filled and absent from the file. The standalone PE reader now
uses the same frame-shape checks as the writer, including the precise
12- or 24-byte carrier header and exact byte count. The CWP1/CWP2
carrier, ABI and CWB3 lock format are unchanged.

This only expands the ordinary fixed raw/writable profile. CMX multi-
object linked image and per-section limits, CWP3/CWP4/CWP5/CWP6
ASLR/import/unwind constraints, section-count and extended relocation
profiles remain separate.

The independent verification generates actual instructions and checks
the full relocated carrier and PE extent. It jumps to far-end code,
reads far RO data, increments/reads the last initialized RW value,
checks BSS initial zero, writes and reads its final value. RX and RW/NX
section protection is enforced by the Linux harness. With 2,097,153
bytes of .text, 1,048,577 of .rdata, 1,048,579 of .data and 16,777,219
of .bss, the actual object is 4,194,653 bytes and the PE is 4,196,864
bytes, returning 27. The old 65,534/65,535 thresholds for all four
sections are checked against the exact previous release. A BSS-only
16 MiB example executes in a small file. At the representation
boundary, a 2,147,467,264-byte BSS yields a 2,048-byte PE with
SizeOfImage 0x7ffff000; one byte beyond that is rejected by both raw
and staged paths. This boundary is header/layout verification, NOT a
claim of executing a 2 GiB image.

Direct/staged, native file and managed fresh/reviewed/replay, caolib
author/locked all produce the exact PE and actually run the large
object. Invalid extents, bad relocations/addends, arithmetic overflow,
carrier inconsistencies, tamper and injected allocation failures refuse
without output. See acceptance.json, sdk-rebuild.json and
cross-regression.txt for receipts. The native Windows tests here use
the Linux Win64 ABI harness (not Windows OS); ARM64/RISC-V64 use
matching QEMU (not physical hardware). Linux x64 uses the exact
unchanged previously source-rebuilt tool pairs and fresh runtime
regressions.
