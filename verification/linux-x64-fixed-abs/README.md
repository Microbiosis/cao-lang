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

## Undefined static weak symbol

`CAO_TEST_WEAK_ZERO=1 bash verification/linux-x64-fixed-abs/verify.sh`
also checks the default-visible undefined weak symbol's static value S=0.
Absolute 64/32/32S expressions use S+A; PC32/PC64 expressions in read-only
or writable data use S+A-P at the actual ET_EXEC virtual address.
The test resolves both PC expressions back to address zero at runtime and
returns 42, with byte-identical replay for both data-section types.
The corresponding PC expressions in ET_REL are refused because the final
virtual address is unknown. A genuinely defined symbol's absolute address
is still rejected in ET_REL. In a static relocatable provider, however,
an unresolved weak absolute expression is independent of deployment address
and may be stored as a checked constant. See the ordinary SDK/manager
four-object weak-zero test. Canonical REX.W MOV through R_X86_64_REX_GOTPCRELX or GOTPCREL with addend -4 becomes same-length MOV r64,0 (flags preserved), in both ET_EXEC and native bound provider carrier. Dynamic weak imports, GOT transfers and other GOT instruction forms remain unsupported.

## Absolute symbols (SHN_ABS)

CAO_TEST_ABS_SYMBOL=1 extends the static linker acceptance to named
strong/weak and local SHN_ABS constants (NOTYPE/OBJECT, default
visibility). R_X86_64_64/32/32S encode S+A without adding the
image base, and SIZE32/64 use the recorded st_size. Absolute constants
can therefore be resolved into a relocatable carrier before the final
load address is known. Unsigned 64-bit arithmetic underflow/overflow
and 32-bit zero/sign-extension truncation fail closed. PC-relative,
GOT, control-transfer and dynamic-image absolute-symbol relocations
remain unsupported; an absolute constant cannot serve as the ABI
entry. The tests cover both public library build entrances, and compare
fixed ET_EXEC and independently linked ET_REL execution with GNU ld.

## Narrow absolute constants

The native multi-object path supports R_X86_64_8 and R_X86_64_16 for
static constants, including SHN_ABS and undefined default-visible weak
symbols (S=0). Code immediates and file-backed RO/RW storage use S+A,
accepting only values representable by zero or sign extension of the
destination: [-128,255] and [-32768,65535]. A named image address uses
the fixed executable base and must satisfy the same range, while a
relocatable provider cannot bake in its future address. Dynamic imports,
overflow, overlapping relocations and out-of-section writes are rejected.

Run `CAO_TEST_ABS_NARROW=1 bash verification/four-object/verify-entrypoints.sh`
for the direct and caolib paths, including independent relocated code
immediates and signed/unsigned data limits. The same flag on
`verification/workspace-replay/verify-x64-managed-objects.py` tests
cross-package RO/RW constants, upgrade, overflow rejection and replay of
the old lock through the native workspace entry.
