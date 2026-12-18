# Dynamic imports in an ordinary locked Cao build (Linux x86-64)

Use the ordinary native bound builder with an independently locked provider
object containing an undefined external call, or the older explicit thunk
in `thunk.S`. The linker can [generate the thunk automatically](../dynamic-auto/README.md).
No change to the application's Cao source or ABI binding is needed. Add `--dynamic SONAME SYMBOL` after
the entry name, for example:

```sh
cao-bound-schedule --native-bound-two ABS_SDK OUTPUT SOURCE BIND ABI ABI_LOCK   A A_LOCK B B_LOCK ENTRY --dynamic libexample.so symbol

caolib deps-exe REGISTRY WORKSPACE LOCK SDK OUTPUT BIND --provider-objects   ABI ABI_LOCK A A_LOCK B B_LOCK ENTRY --dynamic libexample.so symbol
```

The native builder verifies all locks, builds an ordinary Cao executable,
inserts the dynamic import, and publishes only the final executable.
The three- and four-object variants accept the same suffix. Repeat it
once for [two explicit imports](../dynamic-two/README.md). The separate
`cao-dyn-bound` command remains available for explicit postlink of a trusted
locked build that already contains the unique thunk.

The narrow native postlinker accepts one or two explicit, 18-byte numbered import
markers in the executable segment of the supported Cao ELF layout. It
adds the Glibc interpreter and up to two DT_NEEDED/GLOB_DAT imports, redirects the
thunk to an appended writable, non-executable GOT, and preserves the original
app and its other relocations. Names are bounded ASCII without directories.
The resulting executable has no built-in library search directory; for local
tests set `LD_LIBRARY_PATH` to an explicit trusted directory. The imported
function must implement the thunk's calling convention. The object lock
authenticates the original provider snapshot, not the separately loaded
shared library, so use trusted libraries only.

Run `bash verification/dynamic-bound/verify.sh` to rebuild the native
postlinker from the Cao source, perform the ordinary native locked build and
exercise library swaps as well as missing library and symbol cases. C and
the system linker are only development reference tools; the test assembler
and linker make independent fixtures. The released postlinker uses only
Linux system calls. This is not yet arbitrary DSO linking, PIE, TLS,
versioned imports, arbitrary-size import lists, or a source-language import syntax.

Optional single-command facade (uses Bash and same-filesystem hard links
only for staging and publication; both product stages are native):

```sh
./native-toolchain/dynamic/linux-x64/cao-bound-dynamic --native-bound-two \
  "$PWD" ./app libexample.so symbol source.cao binding abi abi.lock \
  provider.o provider.lock thunk.o thunk.lock cao_spark_provider
```

It accepts the equivalent three- and four-object modes, refuses to
overwrite an existing path, and never makes the incomplete static
intermediate visible at the requested output path.

Set `CAO_TEST_DYNAMIC_WRITABLE=1` to exercise the same import together with
real provider `.data` and `.bss` and verify separate RW- loads for storage and GOT.
Set `CAO_TEST_DYNAMIC_ARITIES=1` to also exercise both build commands with
three and four independently locked objects.
