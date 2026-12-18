# Two explicit dynamic imports, Linux x86-64

Append two `--dynamic SONAME SYMBOL` pairs, in thunk-number order, to the
normal two-, three- or four-object build or `caolib deps-exe --provider-objects`.
The separately locked provider must contain one `CAO-DYN-IMPORT-1` and
one `CAO-DYN-IMPORT-2` thunk (each preceded by the two UD2 bytes; see
`helper.S`). The native writer emits separate GOT slots and GLOB_DAT
relocations. Using the same SONAME for different symbols emits only one
DT_NEEDED entry. Duplicate symbols and missing, duplicate or undeclared
markers are rejected without creating a final executable.

The Glibc loader still uses its normal global symbol lookup, not per-DSO
namespaces; use uniquely named exports. The lock covers the provider
objects and the thunk markers, not the runtime shared-library files.
No RPATH or RUNPATH is emitted.

    bash verification/dynamic-two/verify.sh

The test invokes both functions from one ordinary Cao app while the same
provider mutates cross-object initialized data and BSS. Changing only
the first shared library changes output 12 to 13, then changing only the
second changes it to `8d06ffff`. The same-library case deduplicates NEEDED.
The independent DSO fixtures require a test compiler; the actual Cao
build and image postlink run with no PATH tools.
