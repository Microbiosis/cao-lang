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
static int pe_feature_layout_valid(Q rx,Q dl,Q mem,Q extra_bytes,int wide_header){
 if(!rx||rx>~0u||dl>~0u||mem>~0u||mem<dl)return 0;
 Q rw=0x2000ull+alignq(rx+128,4096);
 Q image=rw+alignq(mem,4096)+alignq(extra_bytes,4096);
 Q file=(wide_header?0x800ull:0x600ull)+alignq(rx+128,512)+alignq(dl,512)+alignq(extra_bytes,512);
 return image<0x80000000ull&&file<=~0u;
}
/* Exact DIR64 encoding length from sorted little-endian RVA claims.
 * A page block contains an 8-byte header and two-byte entries, aligned
 * to four bytes. Each slot must be disjoint. Return zero for invalid
 * claims or a directory size outside PE's U32 representation. */
static U pe_site(const B*p){return (U)p[0]|(U)p[1]<<8|(U)p[2]<<16|(U)p[3]<<24;}
static U pe_dir64_size(const B*rows,U n){
 Q bytes=0;U prev=0,entries=0,page=0;
 if(!n)return 0;
 for(U i=0;i<n;i++){
  U v=pe_site(rows+4ull*i),pg=v&~4095u;
  if(i&&(v<prev||v-prev<8))return 0;
  if(!i||pg!=page){
   if(entries)bytes+=8+alignq(2ull*entries,4);
   page=pg;entries=0;
  }
  entries++;prev=v;
 }
 bytes+=8+alignq(2ull*entries,4);
 return bytes<=~0u?(U)bytes:0;
}
/* Fixed import directory continues to occupy the original .idata. */
static int pe_layout_valid(Q rx,Q dl,Q mem){return pe_feature_layout_valid(rx,dl,mem,0,0);}
/* CWP6 keeps original RX-relative code/xdata and planned RW RVAs.
 * .pdata moves behind RW; use its exact extent, without counting its
 * carrier bytes twice in the raw file layout. */
static int pe_unwind_layout_valid(Q rx,Q dl,Q mem,Q ps){
 if(!ps||ps>=rx||(rx-ps)%12||!pe_layout_valid(rx,dl,mem))return 0;
 Q pn=rx-ps,rw=0x2000ull+alignq(rx+128,4096);
 Q image=rw+alignq(mem,4096)+alignq(pn,4096);
 Q file=0x800ull+alignq(ps+128,512)+alignq(dl,512)+alignq(pn,512);
 return image<0x80000000ull&&file<=~0u;
}
#endif
