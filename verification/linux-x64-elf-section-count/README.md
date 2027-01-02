# Linux x64 multi-object ELF ordinary section-count capacity

The locked multi-object prelinker formerly rejected more than 64 section
headers, while automatic DSO reference discovery rejected more than 4,096.
Both now validate the actual ordinary ELF64 table, using the format's
ordinary section-count range (4 through 0xfeff) and an aligned, complete
file-backed extent. No per-section buffer or fixed-capacity replacement
is introduced. The reserved range and extended numbering are explicitly
rejected; they require section-zero and SHN_XINDEX handling not provided
by this profile. Existing allocatable section kinds, relocation policy,
ABI, and lock formats are unchanged.

GNU as constructs objects with 64, 65, 4,096, 4,097 and 65,279 section
headers. The largest real object is 5,222,448 bytes; the live code is
at section 65,273 with PLT32 relocation section 65,274 and symbol table
65,276. Nonallocatable empty sections are valid ordinary sections and
do not change the runtime image. Each object calls a real function in a
third static object or real DSO. Outputs equal the 64-section baseline
byte for byte, including explicit, automatic and hash-pinned DSO routes.
Both static and dynamic applications return 9a06ffff. The previous
public path accepts 64 but rejects the four larger fixtures. The largest
case also passes native locked workspace and caolib static/raw/pinned
builds and actual execution. Eleven malformed cases including a real
GNU-as extended-numbering object are refused without output.

This is the multi-object prelinker and DSO object scan, not the separate
single-provider CSE/CSM/CRP raw decoding path (which still has its own
256-section constraint), nor a claim that arbitrary allocatable section
types or extended section numbering are supported. GNU tools generate
fixtures only; both native tools are independently rebuilt from Cao
source by the preceding SDK generations.
