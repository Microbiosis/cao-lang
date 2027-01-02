# Native AMD64 COFF section-number width

The CMX1/CMX2 multi-object linker accepts ordinary COFF section IDs through
0xfeff (the range LLVM uses before the reserved 0xff00–0xffff values),
and version-2 AMD64 BigObj records with 56-byte headers, 20-byte symbol
rows and 32-bit section IDs. It distinguishes BigObj from version-zero
short imports before archive/member or explicit-object parsing. Class
ID, version, machine, unsupported metadata, file spans, count arithmetic,
auxiliary row shape, and special section IDs are validated before use.
Ordinary -1/-2 are normalized separately from positive BigObj 65535/65534.
Associative COMDAT auxiliary references combine both 16-bit halves only
in BigObj; internal synthetic section-row keys have distinct full-width
names without increasing per-row allocations. The existing CWP/CMX/CWB
wire formats and ABI remain unchanged.

The source of the layout is LLVM's [COFF file structures](https://llvm.org/doxygen/Object_2COFF_8h_source.html)
and [binary format declarations](https://llvm.org/doxygen/BinaryFormat_2COFF_8h_source.html).
The two checked-in gzip fixtures are unmodified LLVM MC 19.1.7 generated
objects (decompress before linking). Reproduce with:
```
python3 generate-llvm.py /path/to/llvm-mc /tmp/cao-bigobj
python3 generate-llvm.py /path/to/llvm-mc /tmp/cao-ordinary --sections 65279
```
The independent fixtures and native tests verify ordinary 65,279 sections
and BigObj 65,538 sections / 131,081 symbol rows. The latter is 6,553,898
bytes. Actual calls and writable loads reach sections 65,534, 65,535,
65,536, 65,537 and 65,538; the highest section's REL32 references the
high-index data symbol. Exact ordered payload and displacement are checked.
Both return 88. BigObj also executes through a CMX2 DIR64 indirect call at
preferred and alternate bases, returning 17. Explicit and archive selected
outputs match; an associative COMDAT child 65,536 selects parent 65,538.
Special absolute, FILE/debug and weak alias rows are checked. The actual
native declared-object lock (6,554,816 bytes), fresh/approved/replay and
caolib explicit author/lock paths agree. 20 negative categories cover
reserved ordinary IDs, malformed format, range, relocation, auxiliary,
allocation and lock inputs. Prior tool refuses both large inputs.

Measured CPU and peak RSS include harness startup; 12 runs for each variant.
Same 16-section workload 1.2435 -> 1.037 ms, 640 KiB unchanged; same
32,767-section workload 44.829 -> 47.3165 ms, 15,360 KiB unchanged.
The BigObj workload takes median 101.7375 ms and 30,592 KiB.
No universal speedup is claimed.

Actual AMD64 machine code is executed in the Linux Win64 ABI harness,
not on Windows OS. This upgrades the CMX cohort, including archive and
managed paths; raw single-object canonical CWP1/2 parsing remains ordinary
COFF. Additional COFF classes, anonymous metadata, unsupported BigObj
versions, actual file/frame and PE address limits remain independent.
