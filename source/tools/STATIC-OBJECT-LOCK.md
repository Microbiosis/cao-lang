# Pure Cao canonical static-object lock verifier (reconstructed)
Input binary frame: raw record length u8, trusted independently bound package[64] and version[32] UTF-8 nonempty and NUL-padded (full-width is allowed), binary actual ABI SHA-256[32], binary actual object SHA-256[32], A6, exactly that many canonical lock record bytes, A7.
Record bytes are `CAO-STATIC-OBJECT<TAB>1<TAB>pkg<TAB>ver<TAB>64lowerhexABI<TAB>64lowerhexOBJ<LF>`. Output is exactly one receipt byte A8 if the entire record matches. Invalid input has no receipt. Bytes outside the one input frame are deliberately not inspected. Supply real size, real computed hashes and trusted identity obtained independently from ABI metadata; this file compares SHA-256 but does not compute it.
The checked in Cao source builds directly with a native Cao compiler.

The Linux ARM64 and RISC-V64 builds each passed a real Spark lock and rejected an altered digest under QEMU. The Windows x64 PE was generated but has not been run.
