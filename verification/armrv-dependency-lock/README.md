# ARM64/RISC-V64 dependency-lock storage

The dependency lock reader allocates the verified regular-file size plus a terminator. It reads exactly that amount, checks EOF and line/control-byte validity, and bounds allocation by the existing grammar (48 package pins, three decimal digits for 1,000 plan roles, field-length limits). It is not a larger fixed metadata buffer. The same reader is used by the locked plan, ordered object roles, and approved-lock snapshot. The lock encoding and public command syntax are unchanged.

Independent constraints remain: registry, manifest, workspace and dependency declarations; package graph pins and per-package rows; plan filename representation; target object and image encoding. x86-64 and Win64 are not changed.

`verify.py --boundary-only` exercises the published target workspace resolver on 600, 701, 999, 1,000, and 1,001 roles. The 1,000-role profile uses long legal package, version, and fragment fields, and checks independently constructed canonical locks, exact plans, explicit locked reconstruction, invalid/truncated/oversized locks, and predecessor behavior. The 1,001-role test must reject without publication. These are metadata and plan tests, not linked programs. That historical
1,001-role refusal is superseded by the later [object plan upgrade](../armrv-object-plan-capacity/README.md).

`--managed` exercises both ordinary real managed profiles with 17 auto and 33 explicit roles. `--wide-lock-managed` additionally uses 243 independent real objects with long legal fields and an actual dependency lock beyond 64 KiB; it checks fresh and reviewed execution against an independently assembled object chain. `--fixture-out DIR` preserves the 1,000-role lock and workspace for the separate component test. Component linker entry `component_start` exercises the exact production copy and ordered-role routines; its receipt is not an executable workspace acceptance. All native execution uses matching QEMU-user and empty PATH.


## Verified results

Both matching target QEMU paths accepted canonical locks at 62,405 (600 roles),
72,798 (701), 103,558 (999), and 274,465 bytes (1,000 long-field roles),
with exact fresh plans and reviewed locked reconstruction. The predecessor
accepted only the first profile. The 1,001-role representation overflow,
truncation, control bytes, trailing rows and oversized invalid locks fail
without output. The large-lock component verified byte-exact approved-copy
and ordered role parsing independently; neither is a claim of a
1,000-object executable.

The [full managed stress](wide-lock-managed.json) uses 243 independently
authored linked roles on each architecture. An actual 67,288-byte lock,
16,396-byte CMS1, matching CMR1 and canonical source plan are verified
through the public fresh and reviewed build routes. The executable returns
262 for input 9 + 10 and refuses overflow; mutated lock rows are rejected.
The regular 17/33-role profiles preserve their exact old outputs (36/52).
All runs use the matching ISA under QEMU-user with empty PATH, not
physical hardware.

[290 source chunks across 12 two-generation products](dual-rebuild.json)
match the corresponding reference and official native decoder.
[16 identical-source chunks](dual-reused-chunks.json) reuse previously
verified output from the same target compiler generation; the remaining
chunks were independently compiled and executed. Exact unchanged prior
SDK products and old/new reference outputs are checked separately.
Native graph, package, wide object/archive, dynamic pools, archive demand,
both 1,962-case linear algebra suites, and x86-64 isolated SDK smoke and
source graph regressions passed.

Five interleaved matching 16-role metadata samples yielded median QEMU
host CPU ARM64 227.431 → 206.940 ms, RISC-V64 155.231 → 166.640 ms;
median RSS was 17,056 KiB for both targets and versions. This mixed result
does not establish universal acceleration; the change is a capacity and
correctness upgrade without format migration.
