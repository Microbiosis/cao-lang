# Linux x86-64 native SDK replay verification

From the distribution root, run:

    bash verification/linux-x64-sdk-replay/verify.sh /absolute/new/result

This never overwrites an existing result directory. The first generation is
built with the distribution's boot compiler; that generation then rebuilds
the native SDK from source, including its rebuilder and split-segment linker.
Both builds use an empty effective PATH. The harness compares both generation
trees, writes file hashes, and stages rebuilt tools to validate app, standard
library and four independently locked third-party objects on the same build.
It also checks the direct executable path with separate RX and R-- load
segments, the ordinary locked path with PC32/PC64 read-only tables,
and independently mapped writable storage and absolute relocations in the
freestanding path.
A separate check uses the rebuilt G2 compiler to reproduce the single-import
dynamic ELF writer and run two different shared-library configurations. Earlier builds may be compared by passing two extra absolute
generation paths; that mode verifies products without recreating them.

GNU as is only used to prepare fixture objects, and GNU ld is only used in
the independent relocatable-output check. The packaged caolib is exercised
as a caller, not self-hosted or rebuilt here. This is a Linux x86-64
verification, not Windows, ARM64 or RISC-V64 SDK acceptance.

The reference catalogue `linux-x64-g2.sha256` records the 81 expected
products. For the shared-library discovery update, the changed bound
scheduler and bound driver were independently rebuilt from the Cao
emitters and compared byte for byte. The DSO scanner's readable C
development reference is not an input to the SDK replay.
