# Linux x86-64 writable storage in the standalone locked linker

`cao-two-object --locked-exec-four` can place one initialized writable
PROGBITS section and one zero-fill writable NOBITS section per locked
object in an independent RW- ELF load segment. Code stays RX, and any
read-only data stays R--. BSS contributes to the memory size but not to
the file bytes. All three segment layouts are checked: RX/R--/RW-,
RX/RW-, and RX/RW- with a BSS-only writable load.

Code and read-only relative references can resolve writable symbols
across locked objects. PLT32 still targets code only. The packed budget
for code, read-only bytes, initialized data, BSS, and section padding is
16 KiB with up to 16-byte section alignment; page separation is outside
that budget. Writable initializers that need their own relocation table,
TLS and writable executable sections are unsupported. The same storage support is available in the
[ordinary locked build](../linux-x64-bound-writable/README.md).

Run `bash verification/linux-x64-writable/verify.sh` from the repository.
GNU as creates four independently locked test objects. The Cao-built
linker runs without PATH tools. A new process observes zero-fill storage
and the initial .data value; mutations persist across calls in that
process and reset on rerun. The test rejects stale locks, over-budget
BSS, excessive alignment, writable executable input and branches to data.

The same linker accepts PC32 and PC64 relative fields in initialized
writable data in the ordinary bound app/provider path. Run
`CAO_TEST_DATA_RELOC=1 bash verification/linux-x64-bound-writable/verify.sh`:
the two-, three-, and four-object apps follow relative addresses to code
and read-only values, and reject re-locked overflow and overlapping
writes. This still does not permit absolute addresses in those movable
providers. Absolute addresses in writable data are restricted to the
fixed-address executable path.
