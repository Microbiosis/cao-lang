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
segments. Earlier builds may be compared by passing two extra absolute
generation paths; that mode verifies products without recreating them.

GNU as is only used to prepare fixture objects, and GNU ld is only used in
the independent relocatable-output check. The packaged caolib is exercised
as a caller, not self-hosted or rebuilt here. This is a Linux x86-64
verification, not Windows, ARM64 or RISC-V64 SDK acceptance.

Reference run: these exact sources rebuilt 81 regular outputs in both
generations, with a byte-for-byte match. The reference catalogue is
`linux-x64-g2.sha256`. The rebuilt freestanding prelinker's SHA-256 is
`aa43c798ba56e14daa20ead2dc30f46a539a6b627994263d5e168199394d59b8`.
