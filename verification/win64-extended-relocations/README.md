# AMD64 ordinary COFF overflow relocation tables and native streaming rebuild

The ordinary COFF reader and CMX1/2 object reader share the overflow-record
validation in `win64-coff-limits.reference.h`. When section characteristics
include `IMAGE_SCN_LNK_NRELOC_OVFL` (0x01000000), the 16-bit header count must
be 0xffff. The first 10-byte record is not a relocation: its VirtualAddress is
the total table-record count including that record, its symbol and type fields
are zero. Actual count is total minus one, at least 65,535. The ordinary
non-overflow count of 65,535 remains accepted. The whole table (including the
sentinel) is part of occupied-span validation, with a 64-bit byte calculation
before narrowing; only real records participate in relocation application.
Section auxiliary relocation count saturates at 0xffff. Existing relocation
types, source/target bounds, exact symbols, nonoverlap, signed image range,
raw file layout and CMX archive validations are unchanged. No new carrier or
lock format is needed.

The previous native SDK rebuilder refused output larger than 65,535 bytes
and sources over 2 MiB. The new unified workspace helper is 65,536 bytes, so
a seed transition is necessary. The previous rebuilder first reconstructs
the new small `cao-sdk-rebuild.exe` from its Cao source, then this new
rebuilder reconstructs the whole SDK. It streams the existing seven delta
opcodes in 64 KiB reads, retaining at most five incomplete UTF-8 bytes.
The first UTF-8 bytes select the sole possible opcode; the full bytes are
compared. Output grows geometrically with actual decoded bytes, bounded by
the existing signed PE image model and real allocation failure. It checks
complete input and canonical two-section PE layout before creating output;
no new compiler instruction or source language is introduced.
Development C references are not the runtime or the native reconstruction
dependency. The distributed Cao byte-emitter sources are the reconstructed
products.

## Verification

```sh
python3 -B verification/win64-extended-relocations/verify.py \
  --receipt /tmp/extended.json
# Optional independent genuine COFF source assembly and previous-seed check:
python3 -B verification/win64-extended-relocations/verify.py \
  --receipt /tmp/llvm-extended.json --llvm /path/to/llvm-mc \
  --prior /path/to/previous/native-toolchain/experimental/win64
```

- Raw CWP1 and CMX1 real REL32 counts 65,534/65,535/65,536/65,537; all
  programs execute, 65,535 ordinary count also remains byte-exact. The
  Raw writable CWP2 additionally applies 65,537 actual .data REL32 and
  reads the final computed negative displacement. The old parser refuses extended records. The original LLVM MC 19.1.7
  objects corroborate the flag and sentinel at each boundary.
- Explicit and archive-selected CMX2: 65,537 real ADDR64 records in ONE
  .data contribution, 659,968-byte PE executes at preferred and alternate
  mapped base and reads the last relocated pointer; all 132,108 bytes
  of the DIR64 directory match an independent page-block oracle. Original LLVM data
  object gives the same behavior. Version-1 unwind: genuine .pdata with
  65,538 ADDR32NB records (21,846 procedures), 262,152-byte exception table;
  real call of the final procedure returns 42. This is metadata and normal
  execution, not Windows exception dispatch validation.
- Real raw-object lock, native file fresh, unified fresh/reviewed/replay and
  caolib output reproduce identical application. 53 refusal checks,
  including wrong/overflow counts, nonzero sentinel fields, overlap,
  final invalid row, invalid output shape and allocation failure. Five
  token split positions and input exceeding 2 MiB under a 128 KiB maximum
  individual allocation pass. The prior rebuilder reconstructs new seed;
  new seed produces exact 65,536-byte helper, and a 6,315,727-byte
  substantive emitter source produces a 1,050,624-byte PE whose entry
  jumps to the 1 MiB far instruction and executes exit 42.
- Same-input 12 alternating runs on the Linux ABI harness measure CPU
  user+system and RSS in `performance.json`. Not a universal performance
  guarantee; input/output scope and loader differ from native Windows.
- Microsoft PE format: https://learn.microsoft.com/en-us/windows/win32/debug/pe-format
  ; LLVM COFFObjectFile implementation:
  https://llvm.org/docs/doxygen/COFFObjectFile_8cpp_source.html

The remaining ordinary section number is signed 16-bit (not BigObj).
PE signed-RVA layout, U32 carrier lengths, supported relocation and
section profiles, fixed scalar-pair ABI, real resources and OS limitations
remain. Import-library inert scaffolding retains its independent strict
profile. Linux Win64 ABI harness is not Windows OS; QEMU is not physical
ARM64/RISC-V64 hardware.
