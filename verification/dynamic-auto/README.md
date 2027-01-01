# Automatic dynamic function thunks for ELF64 x86-64

Compile a provider with normal undefined external function calls. The
locked Cao linker matches those calls to the names explicitly listed
in `--dynamic SONAME SYMBOL`, and generates the import thunks and GOT
relocations itself. The provider needs no hand-written import marker.
Up to eight such declarations are supported in the ordinary native build
and in `caolib deps-exe --provider-objects`. Statically defined symbols
continue to resolve normally. The older explicit-thunk input still works.

For discovery, append `--shared PATH.so ...` instead of
`--dynamic` to either ordinary build command. Cao reads the actual external
relocations and matches unresolved names against the designated ELF64
x86-64 files' dynamic symbol tables. It takes the library name from
`DT_SONAME`. No symbol names, thunks, compiler invocation, or system
linker invocation are needed at build time. Ordinary static definitions
take precedence. A referenced import must have exactly one matching visible global export, and each supplied DSO must contribute
at least one import. Up to eight imports and eight DSOs are accepted.
See [versioned functions and direct GOT data](../dynamic-versioned/README.md)
for the additional ELF forms and bounds. The scanner uses PT_DYNAMIC and accepts DSOs without a section table.
Explicit DSO discovery uses private actual-length snapshots and no fixed 16 MiB buffer. It does not chase transitive dependencies. Discovery cannot be mixed with explicit binding. Declared DSO source output now uses the same SHA length and actual resource bounds; independent import/table profiles remain.

Run again with `CAO_TEST_DYNAMIC_NO_PLT=1` for GCC's GOTPCRELX call and
tail-jump encodings. Explicit binding requires a relative call or
tail-jump at a validated instruction. Absolute pointers, TLS and PIE
remain unsupported. Files supplied
at build time are inspected, not loaded, and are not pinned by provider
object locks. The runtime still chooses libraries by SONAME; supply
trusted compatible DSOs through the normal loader search policy. The system Glibc loader
resolves the runtime symbols through standard ELF metadata.

    bash verification/dynamic-auto/verify.sh

The test compiles a regular C provider to ELF objects with two real
`R_X86_64_PLT32` undefined function references. Its separate assembly
shim adapts the repository's sample provider convention to the C calling
convention; the shim contains no dynamic placeholders. Both direct and
managed builds run the same standard-library/application code, use
writable cross-object storage, and invoke two DSO functions. Swapping
one DSO at a time changes stdout without rebuilding the executable.
The test compiler supplies independent objects/libraries only; the Cao
build itself runs with an empty PATH.
