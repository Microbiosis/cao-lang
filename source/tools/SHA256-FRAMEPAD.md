# Pure Cao SHA-256 framing (u24, reconstructed)
Input: trusted true raw length (u24 little endian), exactly those bytes, A5. Output: A3 then one or more B0 / 64-byte block records then E0. Invalid terminal marker may leave partial internal output but does not produce E0. Consumer must parse E0 only on record boundary and not trust a suffix byte (raw payload can contain arbitrary bytes).
Implements FIPS-style 0x80 padding, minimum zeros and big-endian 64-bit length in bits. Only padding, not SHA-256 compression. The input must be framed by the actual byte count, and does not detect trailing bytes after its single frame.

The Linux ARM64 and RISC-V64 builds each matched nine independent padding vectors under QEMU, including 55/56 and 63/64 byte boundaries. The Windows x64 PE was generated but has not been run.

This standalone u24 tool is retained for known-vector and cross-target use; the Linux x86-64 native public digest driver now generates the equivalent standard padding directly without its length-prefix limit.
