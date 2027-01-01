# Dynamic CWP6 AMD64 unwind procedure records

The CMX1 linker and CWP6 writer no longer impose a fixed 256-procedure
limit. Raw .xdata record parsing continues to validate the version-1
non-handler encodings. A bit index allocated from the actual .xdata
extent marks only validated aligned record starts (one bit per four
bytes), with constant-time lookup for every .pdata reference; each
reference still validates the prolog size against its procedure range.
The linker lazily indexes each referenced raw section and validates the
merged table again. Whole 12-byte .pdata triples are heap-sorted in
O(n log n) independent of input order, then checked for non-overlap.

The PE writer independently validates the exact code/xdata/pdata
layout and reserves all actual aligned .pdata pages after RW while
preserving the original code, xdata and RW RVAs. The raw file extent
accounts for the procedure table once. To permute initialized RW and
.pdata in place it saves the smaller of their actual byte extents,
or uses no scratch when RW is virtual-only. It explicitly checks the
three alignment pads against the guaranteed 4 KiB tail room; no fixed
stack buffer remains. U32 carrier fields, PE signed <2 GiB alignment,
CWP6's four trailer words, ABI and CWB3 formats are unchanged.

## Independent acceptance

The six original COFF objects in objects/ were produced by LLVM MC
19.1.7 targeting x86_64-pc-windows-msvc from ordinary .seh_proc,
.seh_stackalloc and .seh_endprologue assembly. generate-llvm.py
recreates each exactly:

```sh
for n in 255 256 257 4097; do
  python3 generate-llvm.py llvm-mc "objects/rows-$n.obj" "$n" a_tail 42
done
python3 generate-llvm.py llvm-mc objects/large-a.obj 21844 a_tail 19
python3 generate-llvm.py llvm-mc objects/large-b.obj 21844 b_tail 23
```

- 255 and 256 original records match the parent release byte-for-byte;
  257 is correctly rejected by the parent and executes in the new build.
- 43,688 actual unwind procedure records from two independent original
  COFF objects (21,844 each, each .pdata containing 65,532 ordinary
  input relocations), .pdata 524,256 bytes and .xdata 349,504 bytes,
  2,536,960-byte PE, 3,072,000-byte loaded image. The application calls
  the last framed function of each contribution, reads the last
  initialized RW value, and exits 49. Reverse both raw .pdata tables
  and their relocation triples: the output is byte-identical and runs.
- 4,097 records with no RW, 513 bytes RW and 1,048,579 bytes RW
  exercise both permutation scratch branches and no-scratch path.
  An independent oracle checks every code/xdata/RVA triple, raw padding
  and exact section and exception-directory fields.
- 4,097 records' 13-page .pdata section is included in the signed
  image boundary. Producer and split writer accept exactly 0x7ffff000
  mapped bytes; one more byte of virtual BSS is refused (layout only).
- 4,097 original LLVM records from actual declared object manifest,
  264,032-byte CWB3 lock and 143,360-byte PE, exit 49. Fresh native
  author/review/replay and explicit caolib author/locked reproduce it.
- Sixteen distinct refusal categories include malformed/reordered or
  overlapping RVA claims, interior/late xdata, prologs and relocations,
  frame/count, index and permutation allocation failures and lock tamper.
- Independent llvm-readobj 19.1.7 reports exactly 43,688 RuntimeFunction
  records in the linked PE; all six object files were regenerated and
  compared byte-for-byte. See llvm-fixture-check.txt.
- Same 256-row workload measured 12 times on each release; large original
  and reversed inputs measured separately. See performance.json; timings
  include process and harness overhead and are not isolated sort timings.

The underlying COFF per-input-section relocation count remains U16;
extended count overflow, handler/chained unwind, machine frames,
new unwind opcode versions, ASLR/short import combination with CWP6,
and other independent input section/import/archive/ABI limits remain
outside this profile. The tests execute normal calls to actual framed
procedures under the Linux Win64 ABI harness and inspect metadata;
they do NOT validate Windows OS stack unwinding or exception dispatch.
ARM/RISC-V matching QEMU regressions are not physical board acceptance.

Run:
```sh
python3 verification/win64-unwind-capacity/verify.py --receipt /tmp/unwind-capacity.json
python3 verification/fixtures/win64-coff-provider/verify-sdk-rebuild.py --receipt /tmp/sdk.json
```
