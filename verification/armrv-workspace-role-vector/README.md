# ARM64 / RISC-V64: role vectors for native workspace discovery

The native range solver, locked plan verifier and bundle builder no longer
share an arbitrary sixteen-role array. The solver grows its sorted discovered
fragment vector only as validated manifest declarations require it; after
resolution, the combined use table allocates exactly its actual entries. The
locked verifier preserves package and fragment order, source digests, graph
reachability and explicit roles. At the builder, workspace role names are
bounded by the actual number of reviewed lock rows, and the final role order,
CSP1 plan and CMS1 source descriptor are dynamically allocated.

CMS1 is unchanged: magic, U32 member count, then one U32 source length and a
64-byte source digest per provider-side member. The reviewed compare copies
and checks each chunk, including descriptors longer than the 16 KiB copy buffer.
CMR1 continues to spool the exact private object files. Cleanup walks the
actual cache/plan extent rather than the old sixteen-role constant.
The object linker from the preceding release remains unchanged.

At that release, the three-digit private plan names (000..999), 64 KiB dependency metadata
lock, per-package 128 file rows, 48 pinned packages and existing version
solver/ABI constraints remain separate. No promise of unlimited workspace
roles or removal of all metadata limits. Ordinary explicit source workspace
and x64 profiles retain their independent previous contracts. The later
[ARM/RV object plan upgrade](../armrv-object-plan-capacity/README.md)
removes the three-digit naming ceiling.

## Test coverage

The [actual role workspace verifier](verify.py) tests exact locked plan
reconstruction at 16, 17, 33, 129, 257 and 401 distinct roles, comparing
the 16-role predecessor result byte-for-byte and requiring old rejection
above 16. The separate boundary run constructs the expected dependency
lock independently: 600 roles, 62,405 lock bytes and 39,005 CSP1 bytes
are accepted; 701 roles would require 72,798 lock bytes, exceeding the
unchanged 64 KiB metadata boundary, and refuse without publication.

The managed run builds 17 automatic roles and 33 roles with three
explicit ABI owners; each extra fragment is independently emitted,
with real named cross-object calls, exact CMS1 and CMR1 source/object
hashes, and reviewed replay. Omitted, permuted and wrong-hash lock rows
must refuse without output. The optional 243-role stress separately
exercises a formal CMS1 descriptor exceeding 16 KiB.

The [production-transfer component fixture](chunk-reference.c) isolates
the exact same transfer_source function, not the whole builder.
[Boundary cases](verify-chunk.py) exercise descriptors of 960, 16,328,
16,396, 32,716, 32,784 and 40,808 bytes on both target ISAs, exact
author/reviewed copies, first/last/chunk-boundary tampering, truncation
and trailing bytes. This is not a claim that 600-role executable
workspaces have been built. Full workspace behavior is established
separately by the managed test.

## Verified profiles

Both target-native fresh and reviewed builds executed 17 automatic roles
(result 36 for input 9+10) and 33 roles with explicit ABI owners (result
52); exact CBL3/CMS1/CMR1 and canonical plan bytes were independently
checked, as well as six lock mutation refusals per target and private-stage
cleanup. The 33-role CMS1 is 2,116 bytes; CMR1 is 18,012 (ARM64) and
22,796 bytes (RV64). The developer component verifies larger descriptor
transfer boundaries separately. The [600-role resolution receipt](metadata-boundary.json)
is metadata/plan acceptance, not a 600-object executable claim.

For five interleaved pairs on the exact shared 16-role resolution case,
median QEMU host CPU time ARM64 196.653→190.735 ms, RISC-V64
140.111→149.680 ms. RSS medians both 16,688 KiB. The measurements include
a shared host workload, and changes are mixed; this is a capacity and
correctness change rather than a universal speed improvement.

All twelve target-matching generation products have been independently
reconstructed by compiling and executing [288 real Cao source chunks](dual-rebuild.json)
with the respective two verified compiler generations. The reference,
each reconstructed binary, official decoder and distributed binaries match
exactly. [Unchanged SDK evidence](sdk-reuse.json) checks four compiler pairs,
28 unchanged ARM/RV generation products, 85+24 x64 products and 12 Win64
products; [old/new reference compilation](reference-equality.json) verifies
unchanged ARM/RV and x64 reference outputs.

The [native graph regressions](native-graphs.json) check canonical discovery,
14 pinned-graph refusals per target, and 19 ordinary source-lock refusals
both v1/v2 per target. [Native package routes](native-package.log),
[wide-object](wide-object-managed.json), [dynamic-pool](pools-managed.json),
[archive-demand](demand-managed.json) managed builds and old-lock replay,
and [ARM64](arm64-linalg.json)/[RV64](riscv64-linalg.json) 1,962 linalg
comparisons per target passed. The unchanged native linker has the prior
52 direct-link profile evidence. No new physical hardware or Windows OS
execution is asserted. The optional 243-role full stress is not counted
in this release's verified managed scope; the full public build has been
verified through 33 roles, while larger metadata and component bounds
are tested separately.
