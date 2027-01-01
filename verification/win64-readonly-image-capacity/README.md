# Dynamic fixed read-only Win64 PE image

Ordinary raw AMD64 COFF read-only providers (.text and optional .rdata)
no longer reject a valid image merely because .text exceeds 1,048,516
bytes or either mixed section exceeds 65,534 bytes. The independent
CWP1-to-PE entry uses the shared dynamic, exact input snapshot with
separate output-prefix allocation. Direct, locked and workspace
builds use the same checked layout and emit their prior CWP1 format.
Writes are chunked at 64 KiB with exact acknowledgement validation.

The read-only format requires a nonempty image and a valid entry
offset. Section offsets, alignment and total image size are calculated
with 64-bit arithmetic before narrowing; the fixed PE32+ signed RVA
code-model limit is below 2 GiB including the stub and aligned header
RVAs. Both actual relocation ranges and their signed displacement
are checked. Snapshot U32 representation and physical allocation/IO
remain explicit bounds. Not a claim of arbitrary 2 GiB OS-tested
binaries. The existing CWP2 writable section caps, CMX linked-image
and extended import/unwind/ASLR capacities are not expanded here.
No ABI, application-source, CWP or CWB3 migration is necessary.

The verification uses independent COFF records and instructions.
The first instruction jumps across the .text section and the far-end
routine reads the final four bytes of .text or .rdata. It compares the
entire relocated carrier and complete emitted PE, checks PE section
sizes and image alignment, and executes the application. In the Linux
Win64 ABI harness, the mapping now follows the validated image size
instead of a fixed 2 MiB fixture buffer, and the new application runs
with section-derived protection flags enabled.

The exact prior release is compared at historical boundaries:
65,534/65,535 bytes per mixed section; 1,048,516/1,048,517 bytes of
single .text; CWP1 frame 1,048,576/1,048,577 bytes. The largest case
has 2,097,153 bytes of executable .text and 1,048,577 bytes of .rdata,
3,145,908 bytes of actual COFF, and 3,147,776 bytes of PE. The far jump
and data reference both execute (exit 42). The identical raw object
goes through author, locked, file workspace and managed workspace
fresh/reviewed/replay, and caolib author/locked forms. Malformed span,
offset, target, signed addend, carrier size/entry, truncation, appended
bytes, tamper and injected resource failures refuse before output.

See acceptance.json and sdk-rebuild.json for actual native ABI fixture
and double-generation receipts. Linux x64 regression uses the exact
unchanged previous source-rebuilt compiler/tool pairs. ARM64 and
RISC-V64 run matching QEMU, not physical hardware. No real Windows OS
test is claimed.
