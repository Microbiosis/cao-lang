# Linux x86-64: Functions, data, and GNU symbol versions

Append one or more `--shared PATH.so` options to the ordinary locked
native build or `caolib deps-exe --provider-objects`. The linker reads
the explicitly supplied ELF files; the executable needs only their
SONAMEs at runtime. Discovery uses PT_DYNAMIC with SysV or GNU hash
metadata, not a section table; GNU symbol versions work even when a
packaging tool has removed section-header references. Up to eight dynamic imports total and eight DSOs
are supported. Intended for trusted build inputs. The object locks
do not pin shared libraries and the system loader applies standard
ELF symbol lookup and interposition, not per-DSO isolation.

* A regular ELF external function call becomes a native GOT thunk.
* A PC-relative PIC MOV to an imported data address retains the original
  register and instruction. The final linker redirects it to the GOT
  slot for the real DSO object. The DSO must export a data object, and
  only the validated x86-64 REX_GOTPCRELX MOV form is supported here.
  It can address writable objects; no copied data or accessor is needed.
* An ELF reference `name@VERSION` must match that GNU version definition.
  A bare name can select a default version. The result expresses the
  dependency through standard DT_VERNEED and DT_VERSYM entries.

The stage rejects unresolved and ambiguous symbols, unsupported
relocations, a ninth import and nonexistent versions. No general
symbol interposition policy, TLS, COPY relocation, absolute data
pointer initializer, PIE, or transitive dependency search is implemented.
The loader remains system glibc. The Cao SDK recreates the native tools
from executable byte emitters; readable C/assembly references are for
development and do not run when linking a user program.

Run the integrated regression:

    bash verification/dynamic-versioned/verify.sh
    CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh
    CAO_TEST_SECTIONLESS=1 CAO_TEST_WIDE=1 bash verification/dynamic-versioned/verify.sh

GNU tools create independent ELF fixtures only. Both actual build paths
run in empty PATH; their executable bytes must match. The same program
calls multiple functions, reads and writes exported DSO data and requests
a non-default version while another version of the same function is
present. Replacing data in a DSO changes output without rebuilding.
The wide run checks all eight imports and rejects a ninth. The
sectionless run uses both hash formats and rejects unmapped dynamic-table
pointers. The lower
level `verification/dynamic-many/verify-writer.sh` additionally exercises
eight independent DSOs.
