# Linux x86-64 fixed executable: absolute relocations

The existing locked freestanding `cao-two-object --locked-exec-four`
accepts `R_X86_64_32`, `R_X86_64_32S`, and `R_X86_64_64` from code or
read-only data to symbols present in the linked image. The calculation
uses the actual fixed virtual address; 32 and 32S are checked at their
respective unsigned and signed widths. The 64-bit addition is checked
for signed overflow in this bounded address model. A relocated value is
never silently truncated. Overlapping patches and out-of-section writes
remain errors.

It deliberately refuses these relocations when emitting a relocatable
provider carrier: its eventual load address is not known. The feature
does not apply to the normal application/provider integration, PIE,
DSO imports, TLS, or arbitrary ELF objects.

Run `bash verification/linux-x64-fixed-abs/verify.sh`. The four fixture
objects are made with GNU as only. The native tool checks ABI and object
locks, then emits a real executable under empty PATH. The verifier runs
it, checks output is deterministic, and tests re-locked width/addend
overflow, overlap and relocatable output refusal.

Initialized writable `.data` can also hold these absolute pointers in
the fixed-address executable; `.bss` remains zero-initialized and does
not receive relocation writes.
