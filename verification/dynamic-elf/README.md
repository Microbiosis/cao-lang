# Linux x86-64: standalone dynamic function caller

The shipped `native-toolchain/dynamic/linux-x64/cao-dyn-call` takes a
shared library SONAME and an exported function name. It writes an ELF64
executable to stdout; the new program calls the function with no arguments
and uses its integer result as the process exit code.

```sh
./native-toolchain/dynamic/linux-x64/cao-dyn-call libexample.so example_value > demo
chmod +x demo
LD_LIBRARY_PATH=/absolute/trusted/library-directory ./demo
```

Both names must consist of at most 63 ASCII bytes, beginning with a letter,
digit or underscore; only letters, digits, underscore, period and hyphen
are accepted. The output uses the system Glibc x86-64 interpreter
`/lib64/ld-linux-x86-64.so.2`. The kernel starts that loader via PT_INTERP;
the loader reads DT_NEEDED and resolves one R_X86_64_GLOB_DAT entry before
the call. The executable has a non-executable writable GOT and contains
no RPATH or RUNPATH. Use only a library and lookup path you trust.

Run `bash verification/dynamic-elf/verify.sh` from this repository. A prior
Cao compiler rebuilds the writer byte-for-byte; the writer generates two
different library/import pairs. GNU cc is used only to build independent
shared-library test fixtures. Replacing a library changes the exit code
from 42 to 73 without rebuilding the app; missing library/symbols and
malformed inputs are checked. Product compilation and image generation
do not require those developer reference tools.

This is an explicit experimental command, not general dynamic support
for arbitrary Cao programs. No shared-library authoring, symbol
versioning, PIE, TLS, arbitrary import signatures or package-manager
integration is provided.
