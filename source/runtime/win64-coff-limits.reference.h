#ifndef CAO_WIN64_COFF_LIMITS_H
#define CAO_WIN64_COFF_LIMITS_H
/* SPDX-License-Identifier: MIT
 * CMX1/2: u32 byte length, 8-byte header, 4-byte length and at least
 * 20 payload bytes per top-level record. This arithmetic is a wire
 * representation bound, not an independent object quota. */
enum { CAO_WIN64_PACKET_COUNT_MAX=(0xffffffffu-8u)/24u };
/* PE32+ loaded image must fit the signed 2 GiB RVA/code model.
 * Account for the caller stub, rounded section size and header RVAs in
 * 64-bit arithmetic before any narrowing, allocation or publication. */
static Q alignq(Q n,U a){return (n+a-1)&~((Q)a-1);}
static int pe_layout_valid(Q rx,Q dl,Q mem){
 if(!rx||rx>~0u||dl>~0u||mem>~0u||mem<dl)return 0;
 Q rw=0x2000ull+alignq(rx+128,4096);
 Q image=rw+alignq(mem,4096);
 Q file=0x600ull+alignq(rx+128,512)+alignq(dl,512);
 return image<0x80000000ull&&file<=~0u;
}
#endif
