# Writable storage in an ordinary locked Cao build

Use the existing Linux x86-64 native two-, three-, or four-object build,
or the corresponding `caolib deps-exe --provider-objects` command.
No new option is required when using initialized writable data or BSS.
The source application, ABI, original ELF objects, and object locks are
verified as before. The native prelinker supplies internal layout
metadata. The publisher maps code RX, read-only provider bytes and
binding tables R--, and provider data RW-. BSS is mapped without
file-backed data. A non-writable legacy build retains its old layout.

    bash verification/linux-x64-bound-writable/verify.sh

Two, three, and four independently locked objects use writable storage in
another object; direct and managed output must match. The resulting Cao
program executes standard-library calls and verifies the provider's
initialized and zero-fill storage before and after writes. Stale locks
and already occupied output paths are refused. General ELF, writable
initializers requiring relocations, multiple ABIs and TLS remain outside scope.
