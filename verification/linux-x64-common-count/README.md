# Linux x86-64 multi-object tentative definition capacity

The static prelinker no longer rejects more than 64 distinct ELF
SHN_COMMON symbols. It counts actual tentative symbol rows in the
validated snapshots, allocates dense 32-byte records on that bound,
and allocates a separate power-of-two exact-name index with a load
factor no higher than one half. The FNV-1a hash is only a bucket
selector: full byte equality is checked for every hit, with linear
probing on collisions. Record order is first appearance in the actual
symbol table, preserving old image layout. Duplicate tentative
definitions still merge maximum size and alignment; strong definitions
override COMMON, which overrides weak definitions. Actual image and
relocation bounds and valid symbol visibility/type/alignment remain.

Seven genuine GNU as fixtures exercise 64, 65, 1,024, 4,097 and 16,385
distinct COMMON symbols, including the final dense slot, a collision
pair, duplicate alignment/size merge, and strong/weak precedence. The
largest helper is 623,712 bytes; the live high slot is 16,384. The old
SDK succeeds at 64 and rejects all higher merged cases; the new
native SDK and caolib produce identical executables, all returning
0c06ffff. Four malformed re-locked objects are rejected. Existing
COMMON and fixed-absolute tests independently cover wider storage and
additional rejection cases.

Both independent SDK generations rebuild the native prelinker from its
Cao emitter with empty PATH. No package, lock, ABI, or public format
changes. This removes the count quota, not the separate 63-byte ELF
symbol name profile or maximum 16-byte COMMON alignment; the actual
image and relocation limits also remain.
