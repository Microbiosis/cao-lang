// SPDX-License-Identifier: MIT
/* Development reference. The distributed executable is reconstructed by Cao. */
#define CAO_WIDE_CBL3_SHA
#include "linux-armrv-bound-lock.reference.c"
#include "linux-armrv-object-limits.reference.h"

/* Independent representation limit for image-relative offsets/extents. */
#define IMAGE_OFFSET_MAX 0xffffffffu

enum { APP=1, STANDARD=2, PROVIDER=3, EXTRA=4, BUNDLE=0x31524d43,
       REQUEST=0x33494243, RECORD=0x334c4243, REC_SIZE=216, LOAD_CODE=4096 };
#if defined(__aarch64__)
enum { MACHINE=183, RELOC=261, ABS64=257, ABS32=258, DIRECT=283, CALL=0x94000000, PAGE_ALIGN=65536 };
#else
enum { MACHINE=243, RELOC=57, ABS64=2, ABS32=1, DIRECT=17, CALL=0x000000ef, PAGE_ALIGN=4096 };
#endif

static const B trio_contract[]="cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n";
typedef struct { U site,type,target,addend; } Fix;
typedef struct { U slot,site,cross,target,target_slot,addend,type; } DataRel;
typedef struct { const B *name; U len,at,data,size,pool,weak; Q value; } Named;
typedef struct {const B *text,*pool[3]; B *data[2],*code;
#if defined(__riscv)
 U rvc; /* EF_RISCV_RVC, no other nonzero flag is supported. */
#endif
 U pool_len[3], pool_align[3], ndatafix, calls_std,
    len, align, entry, span, nfix, nlocal, nimport, nexport, ncross, nrel;
 U sym_cap,rel_cap,rel_peak;
 U *data_sites,*data_targets,*data_pool,*data_type,*stdsite,*stdtype,*export_order;
 DataRel *rel;
 Named *imports,*exports; Fix *fixes,*local,*cross;
 B *tables,*scratch; Q table_bytes,scratch_bytes;
} Piece;
/* Static resolution of canonical adjacent GOT load pairs. A known strong
   symbol has a fixed address in the emitted ET_EXEC; replace the load of a
   GOT pointer with direct address formation. No dynamic GOT is created. */
static int absolute_data(U type){return type==ABS64||type==ABS32;}
static U data_width(U type){return type==ABS64?8:(type==ABS32||type==RELOC)?4:0;}
static int got_pair(U type){
#if defined(__aarch64__)
 return (type&65535)==311;
#else
 return (type&65535)==20;
#endif
}
static int address_pair(U type){
 if(got_pair(type))return 1;
#if defined(__aarch64__)
 return (type&65535)==275; /* R_AARCH64_ADR_PREL_PG_HI21; internal low offset */
#else
 return (type&65535)==23; /* R_RISCV_PCREL_HI20; internal high bits encode low site */
#endif
}
/* ADR is a single instruction, never a paired relocation. */
#if defined(__aarch64__)
static int address_single(U type){return type==274; /* R_AARCH64_ADR_PREL_LO21 */}
static int adr_slot(const B *site){
 U word=read32(site);return (word&~31u)==0x10000000u&&(word&31)!=31;
}
/* LD_PREL_LO19 is a literal data load, not a branch or function address.
   Only canonical zero-immediate LDR (W/X/S/D/Q) and LDRSW are supported. */
static U literal_size(U word){
 if(word&0x00ffffe0u)return 0;
 U op=word&~31u;
 if(!(word&0x04000000u)&&(word&31)==31)return 0;
 if(op==0x18000000u||op==0x98000000u||op==0x1c000000u)return 4;
 if(op==0x58000000u||op==0x5c000000u)return 8;
 if(op==0x9c000000u)return 16;
 return 0;
}
#define literal_load(type) ((type)==273)
#define data_address(type) ((type)==RELOC||address_pair(type)||address_single(type)||literal_load(type))
#define instruction_address(type) (address_pair(type)||address_single(type)||literal_load(type))
#define invalid_data_address(type) (!data_address(type))
#else
#define data_address(type) ((type)==RELOC||address_pair(type))
#define instruction_address(type) address_pair(type)
#define invalid_data_address(type) ((type)!=RELOC&&!address_pair(type))
#endif
static U low_offset(U type){
 if(address_pair(type)&&(type>>16))return type>>16;
 return 4;
}
#if defined(__riscv)
#define CODE_ALIGN_MASK mask
#define RELOC_ALIGN_MASK(type) ((type)==RELOC?3u:mask)
#define PAIR_MASK_PARAM ,U mask
#define PAIR_MASK_ARG ,mask
#else
#define CODE_ALIGN_MASK 3u
#define RELOC_ALIGN_MASK(type) 3u
#define PAIR_MASK_PARAM
#define PAIR_MASK_ARG
#endif
static U width(U type){
 if(address_pair(type))return low_offset(type)+4;
#if defined(__riscv)
 if(type==18||type==19)return 8; /* fixed-width CALL / CALL_PLT */
 if(type==16)return 4; /* R_RISCV_BRANCH */
 if(type==44||type==45)return 2; /* R_RISCV_RVC_BRANCH / RVC_JUMP */
#endif
#if defined(__aarch64__)
 if(type==282||type==280||type==279||address_single(type)||literal_load(type))return 4; /* JUMP26, CONDBR19, TSTBR14 */
#endif
 return type==DIRECT||type==RELOC?4:0;
}
static int call_slot(const B *text,U type){
#if defined(__aarch64__)
 U word=read32(text);
 if(address_single(type))return adr_slot(text);
 if(type==280)return !(word&0x00ffffe0u)&&
   (((word&0xff000010u)==0x54000000u&&(word&15)<14)||
    (word&0x7e000000u)==0x34000000u);
 if(type==279)return !(word&0x0007ffe0u)&&(word&0x7e000000u)==0x36000000u;
 if(type==282)return word==0x14000000u;
 if(type==DIRECT)return read32(text)==CALL;
#else
 if(type==44){U word=read16(text)&~0x0380u;return word==0xc001||word==0xe001;}
 if(type==45)return read16(text)==0xa001;
 if(type==16){
  U word=read32(text),funct=(word>>12)&7;
  return (word&127)==0x63&&!(word&0xfe000f80u)&&funct!=2&&funct!=3;
 }
 if(type==DIRECT)return read32(text)==CALL||read32(text)==0x0000006fu;
 if(type==18||type==19)return
   (read32(text)==0x00000097&&read32(text+4)==0x000080e7)||
   (read32(text)==0x00000317&&read32(text+4)==0x00030067);
#endif
 return 0;
}
/* Canonical unsigned-offset integer and AArch64 SIMD/FP loads/stores
   with zero initial immediate. The returned size is the scaled access width. */
static U address_mem_size(U word){
#if defined(__aarch64__)
 U opcode=word&0xfffffc00u;
 if(opcode==0x39000000u||opcode==0x39400000u||opcode==0x39800000u||opcode==0x39c00000u)return 1;
 if(opcode==0x79000000u||opcode==0x79400000u||opcode==0x79800000u||opcode==0x79c00000u)return 2;
 if(opcode==0xb9000000u||opcode==0xb9400000u||opcode==0xb9800000u)return 4; /* STR/LDR/LDRSW */
 if(opcode==0xf9000000u||opcode==0xf9400000u)return 8;
 /* SIMD registers are distinct from the integer base register. The
    Q forms encode a 16-byte access using size=00, opc=10/11. */
 if(opcode==0x3d000000u||opcode==0x3d400000u)return 1;
 if(opcode==0x7d000000u||opcode==0x7d400000u)return 2;
 if(opcode==0xbd000000u||opcode==0xbd400000u)return 4;
 if(opcode==0xfd000000u||opcode==0xfd400000u)return 8;
 if(opcode==0x3d800000u||opcode==0x3dc00000u)return 16;
#else
 U op=word&127,funct=(word>>12)&7;
 if((op==7&&!(word>>20))||(op==39&&!(word&0xfe000f80u))){
  /* F/D registers are distinct from integer bases; F and D memory
     operations retain the integer ABI and the same I/S relocations. */
  if(funct==2)return 4;
  if(funct==3)return 8;
 }
 if((op==3&&!(word>>20))||(op==35&&!(word&0xfe000f80u))){
  if(funct==0||(op==3&&funct==4))return 1;
  if(funct==1||(op==3&&funct==5))return 2;
  if(funct==2||(op==3&&funct==6))return 4;
  if(funct==3)return 8;
 }
#endif
 return 0;
}
static int address_store(U word){
#if defined(__aarch64__)
 if(word&0x04000000u)return !(word&0x00400000u); /* SIMD opc bit 0 distinguishes load/store even for Q. */
 return !(word&0x00c00000u); /* integer opc=00, sign extending loads have opc=10/11 */
#else
 return (word&127)==35||(word&127)==39;
#endif
}
/* The eventual symbol extent is not known for an unresolved reference.
   Check representability/alignment here, actual accessible extent at link. */
static int reference_addend(const B *site,U type,Q addend){
 #if defined(__aarch64__)
 if(address_single(type))return adr_slot(site)&&addend<IMAGE_OFFSET_MAX;
 if(literal_load(type)){U access=literal_size(read32(site));return access&&addend<=IMAGE_OFFSET_MAX-access&&!(addend&(access-1));}
#endif
 if(address_pair(type)){
  U access=address_mem_size(read32(site+low_offset(type)));
  if(!access)return addend<IMAGE_OFFSET_MAX; /* ADD/ADDI forms an address, not a memory access */
  #if defined(__aarch64__)
  if(access==16)return addend<=IMAGE_OFFSET_MAX-access&&!(addend&(access-1));
#endif
  if(access==1||access==2)return addend<=IMAGE_OFFSET_MAX-access&&!(addend&(access-1));
 }
 return addend<=IMAGE_OFFSET_MAX-4&&!(addend&3);
}
static int data_reference(const B *site,U type,U pool,U size,Q addend){
 #if defined(__aarch64__)
 if(address_single(type))return adr_slot(site)&&addend<size;
 if(literal_load(type)){U access=literal_size(read32(site));return access&&size>=access&&addend<=size-access&&!(addend&(access-1));}
#endif
 if(address_pair(type)){
  U word=read32(site+low_offset(type)),access=address_mem_size(word);
  if(access){
   /* Stores may not target read-only pages; all memory accesses must
      fit the symbol, and be naturally aligned in the final layout. */
   if(pool==0&&address_store(word))return 0;
   return size>=access&&addend<=size-access&&!(addend&(access-1));
  }
  return addend<size; /* byte-granular named address, not one-past */
 }
 return size>=4&&addend<=size-4&&!(addend&3);
}
static int intersects(U a,U al,U b,U bl){return (Q)a<(Q)b+bl&&(Q)b<(Q)a+al;}
/* Sort indices of raw primary relocation sites without reordering records.
   A normalized pair occupies its two actual four-byte instructions, not
   the intervening span. A shared high has exactly one raw row. RELAX is
   metadata and excluded after its adjacency/primary check. Each original
   initialized section has at most one RELA table and merged sections are
   disjoint by place(), so section-local occupancy proves global occupancy. */
static void sift_sites(const B *rows,U *order,U root,U n){
 while(root<n/2){
  U child=root*2+1;
  if(child+1<n&&read64(rows+24ull*order[child])<read64(rows+24ull*order[child+1]))child++;
  if(read64(rows+24ull*order[root])>=read64(rows+24ull*order[child]))return;
  U tmp=order[root];order[root]=order[child];order[child]=tmp;root=child;
 }
}
static U raw_code_width(U t){
#if defined(__aarch64__)
 if(t==275||t==311||t==277||t==278||t==284||t==285||t==286||t==299||t==312)return 4;
#else
 if(t==20||t==23||t==24||t==25)return 4;
#endif
 return width(t);
}
static int index_sites(const B *rows,U count,U len,U *order,U *occupied,int data){
 U n=0;
 for(U i=0;i<count;i++){
  U t=read32(rows+24ull*i+8);
#if defined(__riscv)
  if(!data&&t==51)continue;
#endif
  order[n++]=i;
 }
 for(U i=n/2;i;i--)sift_sites(rows,order,i-1,n);
 for(U i=n;i>1;){U tmp=order[0];order[0]=order[--i];order[i]=tmp;sift_sites(rows,order,0,i);}
 Q end=0;
 for(U i=0;i<n;i++){
  const B *r=rows+24ull*order[i];Q at=read64(r);U t=read32(r+8),w=data?data_width(t):raw_code_width(t);
  if(!w||at<end||!within(at,w,len))return 0;
  end=at+w;
 }
 *occupied=n;return 1;
}
#if defined(__riscv)
static U site_index(const B *rows,const U *order,U n,Q at,U absent){
 U lo=0,hi=n;
 while(lo<hi){U mid=lo+(hi-lo)/2;Q v=read64(rows+24ull*order[mid]);if(v==at)return order[mid];if(v<at)lo=mid+1;else hi=mid;}
 return absent;
}
#endif
#if defined(__aarch64__)
/* AArch64 LO12 has no AUIPC-style label. Pair with the nearest
   preceding canonical ADRP writing its base register, require identical
   symbol/addend. Multiple low consumers can share one high, provided
   an earlier consumer does not overwrite its base register. The relocation
   table itself need not be ordered. */
static int prepare_pairs(const B *rows,U count,B *code,U len,const B *symbols,Q ns,U section_id,U *types,U *bases,U *order,U *last PAIR_MASK_PARAM){
 (void)symbols;(void)ns;(void)section_id;
 for(U i=0;i<count;i++){
  const B *r=rows+24*i;U t=read32(r+8);Q at=read64(r);
  if(t>65535||(at&3)||!within(at,4,len))return 0;
  if(t!=277&&t!=278&&t!=284&&t!=285&&t!=286&&t!=299&&t!=312&&!width(t))return 0;
  if(t==275||t==311){U word=read32(code+at),rd=word&31;if(rd==31||word!=(0x90000000|rd))return 0;}
  types[i]=t;bases[i]=i;
 }
 U occupied,highs[32];for(U i=0;i<32;i++)highs[i]=count;
 if(!index_sites(rows,count,len,order,&occupied,0))return 0;
 for(U pos=0;pos<occupied;pos++){
  U i=order[pos];const B *r=rows+24ull*i;U low=types[i];Q at=read64(r);
  if(low==275||low==311){highs[read32(code+at)&31]=i;continue;}
  if(low!=277&&low!=278&&low!=284&&low!=285&&low!=286&&low!=299&&low!=312)continue;
  U lo=read32(code+at),rd=(lo>>5)&31,access=address_mem_size(lo);
  if(rd==31||!((low==277&&(lo&~31u)==(0x91000000|(rd<<5))&&(lo&31)!=31)||
      (low==278&&access==1)||(low==284&&access==2)||(low==285&&access==4)||(low==286&&access==8)||(low==299&&access==16)||(low==312&&lo==(0xf9400000|(rd<<5)|rd))))return 0;
  U found=highs[rd];if(found==count)return 0;
  Q hiat=read64(rows+24ull*found);
  const B *high=rows+24*found;
  U high_type=read32(high+8);
  if(read32(high+12)!=read32(r+12)||read64(high+16)!=read64(r+16)||
     ((high_type==311)!=(low==312)))return 0;
  if(low==312&&(at-hiat!=4||read64(high+16)||!types[found]))return 0;
  if(at-hiat>65535)return 0; /* normalized pair low offset is U16 */
  types[found]=0;types[i]=high_type|((U)(at-hiat)<<16);bases[i]=found;last[found]=i;
 }
 for(U i=0;i<count;i++){
  if(types[i]==275||types[i]==311)return 0;
  if(!address_pair(types[i]))continue;
  U at=(U)read64(rows+24*i),word=read32(code+at),rd=(word>>5)&31;
  /* ADD and LDR write their destination; STR does not. */
  if(got_pair(types[i])){
   /* GOT relaxation changes the intermediate high register. Only accept
      one adjacent, same-register consumer, then rewrite LDR to ADD. */
   if(last[bases[i]]!=i)return 0;
   write32(code+at,0x91000000|(rd<<5)|rd);
  }
  if((word&31)!=rd||(address_mem_size(word)&&(address_store(word)||(word&0x04000000u))))continue;
  if(last[bases[i]]!=i)return 0;
 }
 return 1;
}
#else
/* Normalize the whole relocation section before applying any row.
   A LO12 may be before its HI20 in the table, but must be after it
   in machine code and reference that exact local AUIPC label.
   Multiple consumers may share a high, but a previous consumer may
   not overwrite the base register. */
static int prepare_pairs(const B *rows,U count,B *code,U len,const B *symbols,Q ns,U section_id,U *types,U *bases,U *order,U *last PAIR_MASK_PARAM){
 for(U i=0;i<count;i++){
  const B *r=rows+24*i;
  U t=read32(r+8);Q at=read64(r);
  /* RELAX is an optional permission for a supported primary relocation,
     not a patch. Retain the original layout. Require the exact canonical
     companion immediately after its primary; never let a hint hide an
     unknown, overlapping, or malformed primary relocation. */
  if(t==51){
   if(!i||read32(r+12)||read64(r+16))return 0;
   const B *primary=r-24;U pt=read32(primary+8);
   if(read64(primary)!=at||
      (pt!=18&&pt!=19&&pt!=20&&pt!=23&&pt!=24&&pt!=25))return 0;
   types[i]=0;bases[i]=i;continue;
  }
  if(t>65535||(at&(t==RELOC?3:mask))||((t==44||t==45)&&mask!=1)||
     !within(at,t==24||t==25||t==23||t==20?4:width(t),len))return 0;
  if(t!=24&&t!=25&&!width(t))return 0;
  types[i]=t;bases[i]=i;
 }
 U occupied;
 if(!index_sites(rows,count,len,order,&occupied,0))return 0;
 for(U pos=0;pos<occupied;pos++){
  U i=order[pos];if(types[i]!=24&&types[i]!=25)continue;
  const B *r=rows+24ull*i;
  U label=read32(r+12),low=types[i];Q at=read64(r);
  if(!label||label>=ns||read64(r+16))return 0;
  const B *sym=symbols+24ull*label;
  Q hiat=read64(sym+8);
  if(sym[4]||sym[5]||read16(sym+6)!=section_id||read64(sym+16)||hiat>=at||(hiat&mask)||!within(hiat,4,len))return 0;
  U found=site_index(rows,order,occupied,hiat,count);
  if(found==count)return 0;
  U ht=read32(rows+24ull*found+8);if(ht!=23&&ht!=20)return 0;
  U hi=read32(code+hiat),lo=read32(code+at),rd=(hi>>7)&31,access=address_mem_size(lo),op=lo&127;
  if(!rd||hi!=((rd<<7)|0x17)||
    !((low==24&&(lo&~0xf80u)==((rd<<15)|0x13)&&((lo>>7)&31))||
      (access&&((lo>>15)&31)==rd&&((low==24&&(op==3||op==7))||(low==25&&(op==35||op==39))))))return 0;
  U high_type=read32(rows+24*found+8);
  if(high_type==20&&(at-hiat!=4||low!=24||lo!=((rd<<15)|(3<<12)|(rd<<7)|3)||read64(rows+24*found+16)||!types[found]))return 0;
  if(at-hiat>65535)return 0; /* normalized pair low offset is U16 */
  types[found]=0;types[i]=high_type|((U)(at-hiat)<<16);bases[i]=found;last[found]=i;
 }
 for(U i=0;i<count;i++){
  if(types[i]==23||types[i]==20)return 0;
  if(!address_pair(types[i]))continue;
  U at=(U)read64(rows+24*i),word=read32(code+at),rd=(word>>15)&31;
  if(got_pair(types[i])){
   if(last[bases[i]]!=i)return 0;
   write32(code+at,(rd<<15)|(rd<<7)|0x13);
  }
  if(address_store(word)||(word&127)==7||((word>>7)&31)!=rd)continue;
  if(last[bases[i]]!=i)return 0;
 }
 return 1;
}
#endif
static int named(const B *tab,Q n,U at,const B *key,U size){
 return within(at,size,n)&&same(tab+at,key,size);
}
static U object_name(const B *tab,Q n,U at){
 U i=0;
 while(i<64&&within((Q)at+i,1,n)){
  B c=tab[at+i];
  if(!c)return i;
  if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'||(i&&c>='0'&&c<='9')))return 0;
  i++;
 }
 return 0;
}
/* Index names without moving records: fixups use the original export/import
   indices, and COMMON/weak resolution retains object and declaration order.
   Heap sorting is bounded O(n log n), including adversarial input names. */
static int name_cmp(const Named *a,const Named *b){
 if(a->len!=b->len)return a->len<b->len?-1:1;
 for(U i=0;i<a->len;i++)if(a->name[i]!=b->name[i])return a->name[i]<b->name[i]?-1:1;
 return 0;
}
static void sift_names(const Named *names,U *order,U root,U n){
 while(root<n/2){
  U child=root*2+1;
  if(child+1<n&&name_cmp(names+order[child],names+order[child+1])<0)child++;
  if(name_cmp(names+order[root],names+order[child])>=0)return;
  U tmp=order[root];order[root]=order[child];order[child]=tmp;root=child;
 }
}
static int index_names(const Named *names,U *order,U n){
 for(U i=0;i<n;i++)order[i]=i;
 for(U i=n/2;i;i--)sift_names(names,order,i-1,n);
 for(U i=n;i>1;){
  U tmp=order[0];order[0]=order[--i];order[i]=tmp;
  sift_names(names,order,0,i);
 }
 for(U i=1;i<n;i++)if(!name_cmp(names+order[i-1],names+order[i]))return 0;
 return 1;
}
static const Named *find_export(const Piece *o,const Named *key){
 U lo=0,hi=o->nexport;
 while(lo<hi){
  U mid=lo+(hi-lo)/2;const Named *x=o->exports+o->export_order[mid];
  int cmp=name_cmp(x,key);
  if(!cmp)return x;
  if(cmp<0)lo=mid+1;else hi=mid;
 }
 return 0;
}
/* The original ELF row order is needed by the symbol-ID lookup and the
   ABI records. Index extents independently, by (pool, merged offset).
   Positive, disjoint intervals admit a single predecessor containment
   query. Keep gaps, exact endpoint and separate pools distinct. */
static int interval_less(const U *slot,const U *off,U a,U b){
 if(slot&&slot[a]!=slot[b])return slot[a]<slot[b];
 return off[a]<off[b];
}
static void sift_intervals(const U *slot,const U *off,U *order,U root,U n){
 while(root<n/2){
  U child=root*2+1;
  if(child+1<n&&interval_less(slot,off,order[child],order[child+1]))child++;
  if(!interval_less(slot,off,order[root],order[child]))return;
  U tmp=order[root];order[root]=order[child];order[child]=tmp;root=child;
 }
}
static int index_intervals(const U *slot,const U *off,const U *size,U *order,U n){
 for(U i=0;i<n;i++)order[i]=i;
 for(U i=n/2;i;i--)sift_intervals(slot,off,order,i-1,n);
 for(U i=n;i>1;){
  U tmp=order[0];order[0]=order[--i];order[i]=tmp;
  sift_intervals(slot,off,order,0,i);
 }
 for(U i=1;i<n;i++){
  U a=order[i-1],b=order[i];
  if((!slot||slot[a]==slot[b])&&(Q)off[a]+size[a]>off[b])return 0;
 }
 return 1;
}
static int inside_interval(const U *slot,const U *off,const U *size,const U *order,U n,U pool,Q where,U w){
 U lo=0,hi=n;
 while(lo<hi){
  U mid=lo+(hi-lo)/2,i=order[mid];
  if(slot&&slot[i]!=pool){if(slot[i]<pool)lo=mid+1;else hi=mid;}
  else if(off[i]<=where)lo=mid+1;
  else hi=mid;
 }
 if(!lo)return 0;
 U i=order[lo-1];
 return (!slot||slot[i]==pool)&&where>=off[i]&&within(where-off[i],w,size[i]);
}
static U find_id(const U *ids,U n,U id){
 U lo=0,hi=n;
 while(lo<hi){U mid=lo+(hi-lo)/2;if(ids[mid]==id)return mid;if(ids[mid]<id)lo=mid+1;else hi=mid;}
 return n;
}
static U find_import(const Piece *o,const U *index,U id){
 return id<o->sym_cap&&index[id]?index[id]-1:o->nimport;
}
/* All recorded offsets and lengths remain U32; an aligned sum is checked
   in Q before narrowing. The allocated bytes follow actual merged sections. */
static int place(U *cursor,U align,Q len,U *start){
 Q pos=((Q)*cursor+align-1)&~((Q)align-1);
 if(pos>IMAGE_OFFSET_MAX||len>IMAGE_OFFSET_MAX-pos)return 0;
 *start=(U)pos;*cursor=(U)(pos+len);return 1;
}
static B *pool_alloc(Q n){
 if(!n||n>0x7fffffffffffffffull)return 0;
 long m=sc(222,0,n,3,0x22,-1,0);
 return m<0?0:(B*)m;
}
static void init_piece(Piece *o){o->data[0]=o->data[1]=o->code=o->tables=o->scratch=0;}
static void release_scratch(Piece *o){
 if(o->scratch)sc(215,(long)o->scratch,o->scratch_bytes,0,0,0,0);
 o->scratch=0;
}
static void release_piece(Piece *o){
 for(U i=0;i<2;i++)if(o->data[i])sc(215,(long)o->data[i],o->pool_len[i],0,0,0,0);
 if(o->code)sc(215,(long)o->code,o->len,0,0,0,0);
 if(o->tables)sc(215,(long)o->tables,o->table_bytes,0,0,0,0);
 release_scratch(o);init_piece(o);
}
/* Symbol rows bound import/export counts (a weak or COMMON symbol may
   appear in both); each relocation category is bounded by the actual
   aggregate raw RELA count. Allocate one persistent table arena and a
   short-lived parsing arena sized from verified ELF metadata. Every
   element size is at most sizeof(Named); U32 counts and Q byte products
   cannot overflow the signed syscall size on either 64-bit target. */
static int allocate_tables(Piece *o,U syms,U rels,U peak){
 o->sym_cap=syms;o->rel_cap=rels;o->rel_peak=peak;
 o->table_bytes=(Q)syms*(2*sizeof(Named)+sizeof(U))+(Q)rels*(3*sizeof(Fix)+sizeof(DataRel)+6*sizeof(U));
 o->scratch_bytes=(Q)syms*(14*sizeof(U)+sizeof(B))+(Q)peak*4*sizeof(U);
 if(!(o->tables=pool_alloc(o->table_bytes))||!(o->scratch=pool_alloc(o->scratch_bytes)))return 0;
 B *t=o->tables;
 o->imports=(Named*)t;t+=(Q)syms*sizeof(Named);
 o->exports=(Named*)t;t+=(Q)syms*sizeof(Named);
 o->fixes=(Fix*)t;t+=(Q)rels*sizeof(Fix);
 o->local=(Fix*)t;t+=(Q)rels*sizeof(Fix);
 o->cross=(Fix*)t;t+=(Q)rels*sizeof(Fix);
 o->rel=(DataRel*)t;t+=(Q)rels*sizeof(DataRel);
 U *u=(U*)t;
 o->data_sites=u;u+=rels;o->data_targets=u;u+=rels;
 o->data_pool=u;u+=rels;o->data_type=u;u+=rels;
 o->stdsite=u;u+=rels;o->stdtype=u;u+=rels;o->export_order=u;u+=syms;
 return (B*)u==o->tables+o->table_bytes;
}
static int parse_inner(const B *p,U n,U role,Piece *o){
#if defined(__riscv)
 if(!acceptable(p,n,MACHINE)||read16(p+52)!=64||read16(p+58)!=64||
    read64(p+32)||read16(p+56))return 0;
 U flags=read32(p+48);
 if(flags&~1u)return 0;
 o->rvc=flags&1u;
 U mask=o->rvc?1:3;
#else
 if(!acceptable(p,n,MACHINE)||read32(p+48)||read16(p+52)!=64||read16(p+58)!=64||
    read64(p+32)||read16(p+56))return 0;
#endif
 Q base=read64(p+40);
 U count=read16(p+60),tid=0,syid=0,rid=0;
 U section_slot[256],section_base[256],section_len[256],section_reloc[256];
 for(U i=0;i<256;i++){section_slot[i]=3;section_reloc[i]=0;}
 o->pool_len[0]=o->pool_len[1]=o->pool_len[2]=0;o->pool_align[0]=o->pool_align[1]=o->pool_align[2]=4;o->ndatafix=0;o->calls_std=0;o->nfix=0;o->nlocal=0;o->nimport=0;o->nexport=0;o->ncross=0;o->nrel=0;o->len=0;o->align=4;o->entry=0;o->span=0;
 if(count<3||count>256||!within(base,64ull*count,n))return 0;
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i);
  Q flags=read64(s+8),len=read64(s+32); U kind=read32(s+4);
  if((flags&2)&&len){Q a=read64(s+48);
   if((kind==1&&(flags==2||flags==3))||(kind==8&&flags==3)){
    U slot=kind==8?2:(U)(flags&1);
    if(!len||len>IMAGE_OFFSET_MAX||!a||a>64||(a&(a-1))||!within(read64(s+24),kind==8?0:len,n))return 0;
    /* Merge individually aligned input data sections into three permissions
       pools, retaining each symbol's original section-relative bounds. */
    U dest;
    if(!place(&o->pool_len[slot],(U)a,len,&dest))return 0;
    section_slot[i]=slot;section_base[i]=dest;section_len[i]=(U)len;
    if(a>o->pool_align[slot])o->pool_align[slot]=(U)a;
    continue;
   }
   if(kind!=1||flags!=6||len>IMAGE_OFFSET_MAX||a<CODE_ALIGN_MASK+1||a>64||(a&(a-1))||
      !within(read64(s+24),len,n))return 0;
   if(!tid)tid=i;
   U dest;
   if(!place(&o->len,(U)a,len,&dest))return 0;
   section_slot[i]=4;section_base[i]=dest;section_len[i]=(U)len;
   if(a>o->align)o->align=(U)a;
  }
  if(kind==2){if(syid)return 0;syid=i;}
 }
 if(!syid||(!tid&&role!=EXTRA))return 0;
 // File-backed initialized sections are copied once into exact-size anonymous
 // buffers. Alignment gaps are kernel zero-fill; NOBITS is only layout.
 if(o->len&&!(o->code=pool_alloc(o->len)))return 0;
 o->text=o->code;
 for(U k=0;k<2;k++){
  if(o->pool_len[k]&&!(o->data[k]=pool_alloc(o->pool_len[k])))return 0;
  o->pool[k]=o->data[k];
 }
 for(U i=1;i<count;i++){
  U slot=section_slot[i];if(slot!=4&&slot>=2)continue;
  B *dst=(slot==4?o->code:o->data[slot])+section_base[i];
  const B *src=p+read64(section(p,base,count,i)+24);
  for(U j=0;j<section_len[i];j++)dst[j]=src[j];
 }
 U data_only=!tid;
 const B *sy=section(p,base,count,syid);
 const B *strings=section(p,base,count,read32(sy+40));
 Q so=read64(sy+24),sl=read64(sy+32);
 if(!strings||read32(strings+4)!=3||sl%24||sl<48||read64(sy+56)!=24||
    !within(so,sl,n))return 0;
 Q no=read64(strings+24),nl=read64(strings+32);
 if(!nl||!within(no,nl,n)||p[no]||p[no+nl-1])return 0;
 U rels=0,peak=0;
 // Validate every nonempty relocation header once before allocating any
 // row tables; each original initialized pool/code section has one RELA.
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i);U kind=read32(s+4);Q bytes=read64(s+32);
  if((kind!=4&&kind!=9)||!bytes)continue;
  U codeid=read32(s+44);
  if(codeid>=count||section_slot[codeid]==2||section_slot[codeid]==3||section_reloc[codeid]++||
     kind!=4||read32(s+40)!=syid||bytes%24||read64(s+56)!=24||!within(read64(s+24),bytes,n))return 0;
  Q rows=bytes/24;
  if(rows>0xffffffffu-rels)return 0;
  rels+=(U)rows;if(rows>peak)peak=(U)rows;
 }
 U syms=(U)(sl/24);
 if(!allocate_tables(o,syms,rels,peak))return 0;
 U *u=(U*)o->scratch;
 U *func_id=u;u+=syms;U *func_off=u;u+=syms;U *func_size=u;u+=syms;U *func_key=u;u+=syms;U *func_name_len=u;u+=syms;
 U *data_id=u;u+=syms;U *data_off=u;u+=syms;U *data_key=u;u+=syms;U *data_name_len=u;u+=syms;U *data_slot=u;u+=syms;U *data_size=u;u+=syms;
 U *abs_id=u;u+=syms;U *abs_export=u;u+=syms;
 U *import_index=u;u+=syms;U *types=u;u+=peak;U *bases=u;u+=peak;U *order=u;u+=peak;U *last=u;u+=peak;
 B *used_imports=(B*)u;
 U start=0, def=0, ndata=0, nfunc=0, nabs=0, ncommon=0, data_seen=0, undef[2]={0,0};
 U needed=(o->pool_len[0]?1u:0u)|(o->pool_len[1]?4u:0u)|(o->pool_len[2]?16u:0u);
 for(U i=1;i<sl/24;i++){
  const B *s=p+so+24*i;
  U key=read32(s),kind=s[4],idx=read16(s+6);
  Q at=read64(s+8),sz=read64(s+16);
  if(key>=nl)return 0;
  int is_start=named(p+no,nl,key,(const B*)"_start",7);
  int is_provider=named(p+no,nl,key,(const B*)"provider",9);
  int is_std=named(p+no,nl,key,(const B*)"cao_number_uadd",16);
  /* ELF COMMON: st_value is alignment, not an address. Allocate only
     after selecting all objects; every reference uses the prevailing name. */
  if(idx==0xfff2){
   U klen=object_name(p+no,nl,key);
   if(is_start||is_provider||is_std||kind!=0x11||s[5]||!klen||
      !sz||sz>IMAGE_OFFSET_MAX||!at||at>64||(at&(at-1))||
      o->nexport==o->sym_cap||o->nimport==o->sym_cap)return 0;
   Named *ex=&o->exports[o->nexport++];
   ex->name=p+no+key;ex->len=klen;ex->at=0;ex->data=1;ex->size=(U)sz;
   ex->pool=8;ex->weak=0;ex->value=at;
   Named *im=&o->imports[o->nimport];im->name=ex->name;im->len=klen;im->at=i;im->data=1;im->size=(U)sz;im->pool=8;im->weak=0;im->value=at;
   used_imports[o->nimport++]=1;ncommon++;continue;
  }
  /* Strong global SHN_ABS/NOTYPE constants carry values, not section
     addresses. Only ABS32/64 relocations in initialized named data may
     consume them; no branch or memory dereference is inferred. */
  if(idx==0xfff1&&(kind>>4)!=0){
   U klen=object_name(p+no,nl,key);
   if(is_start||is_provider||is_std||kind!=0x10||s[5]||sz||!klen||
      nabs==o->sym_cap||o->nexport==o->sym_cap)return 0;
   abs_id[nabs]=i;abs_export[nabs++]=o->nexport;
   Named *ex=&o->exports[o->nexport++];
   ex->name=p+no+key;ex->len=klen;ex->at=0;ex->data=2;ex->size=0;
   ex->pool=7;ex->weak=0;ex->value=at;continue;
  }
  if(idx&&idx<count&&section_slot[idx]<3&&(kind>>4)!=0){
   U slot=section_slot[idx];
   U klen=object_name(p+no,nl,key);
   if(is_start||is_provider||is_std||!klen||ndata==o->sym_cap||o->nexport==o->sym_cap||(kind!=0x11&&kind!=0x21)||
      s[5]||!sz||!within(at,sz,section_len[idx]))return 0;
   U offset=section_base[idx]+(U)at;
   data_id[ndata]=i;data_off[ndata]=offset;data_size[ndata]=(U)sz;data_key[ndata]=key;data_slot[ndata]=slot;data_name_len[ndata++]=klen;
   Named *ex=&o->exports[o->nexport++];
   ex->name=p+no+key;ex->len=klen;ex->at=offset;ex->data=1;ex->size=(U)sz;ex->pool=slot;ex->weak=(kind>>4)==2;
   continue;
  }
  U ext=is_std?0:1;
  if(!is_start&&!is_provider&&!is_std){
   if(idx&&idx<count&&section_slot[idx]==4&&(kind==0x12||kind==0x22)){
    U klen=object_name(p+no,nl,key);
    if(s[5]||!klen||nfunc==o->sym_cap||o->nexport==o->sym_cap||!sz||(at&CODE_ALIGN_MASK)||!within(at,sz,section_len[idx]))return 0;
    U offset=section_base[idx]+(U)at;
    func_id[nfunc]=i;func_off[nfunc]=offset;func_size[nfunc]=(U)sz;func_key[nfunc]=key;func_name_len[nfunc++]=klen;
    Named *ex=&o->exports[o->nexport++];
    ex->name=p+no+key;ex->len=klen;ex->at=offset;ex->data=0;ex->size=(U)sz;ex->pool=4;ex->weak=(kind>>4)==2;
    continue;
   }
   if(!idx&&(kind==0x10||kind==0x12||kind==0x11||kind==0x21||kind==0x22)){
    U klen=object_name(p+no,nl,key);
    if(!klen||s[5]||at||sz||o->nimport==o->sym_cap)return 0;
    Named *im=&o->imports[o->nimport++];
    im->name=p+no+key;im->len=klen;im->at=i;im->data=(kind&15)==1;im->weak=(kind>>4)==2?2:0;im->size=0;im->pool=kind==0x10?7:0;im->value=0;
    continue;
   }
   if((kind>>4)!=0)return 0; /* untyped weak and other unsupported symbol kinds */
   continue;
  }
  if(s[5])return 0;
  if(!idx){
   if(is_start||(role!=APP&&(role<PROVIDER||!is_std))||undef[ext]||at||sz||(kind!=0x10&&kind!=0x12))return 0;
   undef[ext]=i;continue;
  }
  if(idx>=count||section_slot[idx]!=4||kind!=0x12||!sz||(at&CODE_ALIGN_MASK)||!within(at,sz,section_len[idx]))return 0;
  if(is_start){if(role!=APP||start)return 0;start=i;}
  else{if(role!=(is_std?STANDARD:PROVIDER)||def)return 0;def=i;}
  o->entry=section_base[idx]+(U)at;o->span=(U)sz;
 }
 if(role==EXTRA){
  if(def||start||undef[1]||(data_only?((!ndata&&!nabs&&!ncommon)||undef[0]):!nfunc))return 0;
 }else if((role==APP&&(!start||!undef[0]||!undef[1]||def))||(role!=APP&&(!def||start||(role!=PROVIDER&&undef[0])||undef[1])))return 0;
 for(U k=0;k<nfunc;k++)
  if(o->span&&intersects(func_off[k],func_size[k],o->entry,o->span))return 0;
 if(!index_names(o->exports,o->export_order,o->nexport)||
    !index_names(o->imports,import_index,o->nimport))return 0;
 for(U k=0;k<o->nimport;k++)
  if(o->imports[k].pool!=8&&find_export(o,&o->imports[k]))return 0;
 /* A reference to a defined weak symbol must use the prevailing global
    definition, including references originating in its own object. Give
    each weak definition an internal lookup slot; undefined weak imports
    are restricted to zero-addend initialized absolute pointer cells. */
 for(U k=0;k<ndata+nfunc;k++){
  U id=k<ndata?data_id[k]:func_id[k-ndata];
  Named key={0};key.name=p+no+(k<ndata?data_key[k]:func_key[k-ndata]);
  key.len=k<ndata?data_name_len[k]:func_name_len[k-ndata];
  const Named *ex=find_export(o,&key);
  if(!ex)return 0;
  if(ex->weak){
   if(o->nimport==o->sym_cap)return 0;
   Named *im=&o->imports[o->nimport];im->name=ex->name;im->len=ex->len;im->at=id;
   im->data=ex->data;im->size=ex->size;im->pool=ex->pool;im->weak=ex->weak;im->value=0;
   used_imports[o->nimport++]=1;
  }
 }
 /* Name keys are no longer used after weak-reference creation. Reuse these
    two exact-size arrays for extent indexes, adding no parsing memory. */
 U *func_order=func_key,*data_order=data_key;
 if(!index_intervals(0,func_off,func_size,func_order,nfunc)||
    !index_intervals(data_slot,data_off,data_size,data_order,ndata))return 0;
 /* Reuse the temporary import sort index as a direct checked ELF row map. */
 for(U i=0;i<syms;i++)import_index[i]=0;
 for(U i=0;i<o->nimport;i++){
  U id=o->imports[i].at;if(id>=syms||import_index[id])return 0;import_index[id]=i+1;
 }
 if(needed&&!ndata)return 0;
 /* Pure data members export their pools to other objects, so local
    self-references are not required. Every nonempty pool must nonetheless
    have a named definition. The three ABI roles retain their old rules. */
 if(data_only){
  U exported=0;
  for(U k=0;k<ndata;k++)exported|=1u<<(2*data_slot[k]);
  if(exported!=needed)return 0;
 }
 if(undef[0])needed|=2;
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i); U kind=read32(s+4);
  if((kind!=4&&kind!=9)||!read64(s+32))continue;
  U codeid=read32(s+44);
  /* The relocation headers were checked in the counting pass. */
  Q at=read64(s+24);
  /* Position-relative and absolute data entries are serialized into initialized RO/RW
     pools, never NOBITS. The origin must be a named data cell. */
  if(section_slot[codeid]<2){
   Q bytes=read64(s+32);U slot=section_slot[codeid],occupied;
   if(!index_sites(p+at,(U)(bytes/24),section_len[codeid],order,&occupied,1))return 0;

   for(U j=0;j<bytes/24;j++){
    const B *r=p+at+24*j;Q where=read64(r),addend=read64(r+16);
    U id=read32(r+12),type=read32(r+8),w=data_width(type);
    if(!w||(where&(w-1))||!within(where,w,section_len[codeid])||
       (absolute_data(type)&&read64(section(p,base,count,codeid)+48)<w)||
       (absolute_data(type)?addend>=IMAGE_OFFSET_MAX:((addend&3)||addend>IMAGE_OFFSET_MAX-4))||o->nrel==o->rel_cap)return 0;
    where+=section_base[codeid];
    if(where&(w-1))return 0;
    if(read32(o->data[slot]+where)||(w==8&&read32(o->data[slot]+where+4)))return 0;
    if(!inside_interval(data_slot,data_off,data_size,data_order,ndata,slot,where,w))return 0;
    U target=find_id(data_id,ndata,id);
    U im=find_import(o,import_index,id),fn=find_id(func_id,nfunc,id);
    DataRel *f=&o->rel[o->nrel++];f->slot=slot;f->site=(U)where;f->addend=(U)addend;f->type=type;
    U constant=find_id(abs_id,nabs,id);
    if(constant<nabs&&absolute_data(type)){
     f->cross=2;f->target=abs_export[constant];f->target_slot=7;
    }else if(target<ndata&&im==o->nimport){
     if(absolute_data(type)?addend>=data_size[target]:(data_size[target]<4||addend>data_size[target]-4))return 0;
     f->cross=0;f->target=data_off[target];f->target_slot=data_slot[target];
     if(role>=PROVIDER)rid|=1u<<(2*data_slot[target]);else data_seen|=1u<<(2*data_slot[target]);
    }else if(absolute_data(type)&&!addend&&((fn<nfunc&&im==o->nimport)||id==def||id==start)&&id){
     f->cross=0;f->target=fn<nfunc?func_off[fn]:o->entry;f->target_slot=4;
    }else if(absolute_data(type)&&!addend&&id&&(id==undef[0]||id==undef[1])){
     U fixed=id==undef[0]?0:1;
     f->cross=0;f->target=0;f->target_slot=5+fixed;
     rid|=role>=PROVIDER?2u:1u<<fixed;
    }else if(im<o->nimport&&(o->imports[im].weak!=2||(absolute_data(type)&&!addend))&&(o->imports[im].data||(absolute_data(type)&&(!addend||o->imports[im].pool==7)))){
     f->cross=1;f->target=im;used_imports[im]=1;
     if(target<ndata){if(role>=PROVIDER)rid|=1u<<(2*data_slot[target]);else data_seen|=1u<<(2*data_slot[target]);}
    }else return 0;
   }
   continue;
  }
  if(role>=PROVIDER){
   Q bytes=read64(s+32);

   U seen=0;

   if(!prepare_pairs(p+at,(U)(bytes/24),o->code+section_base[codeid],section_len[codeid],p+so,sl/24,codeid,types,bases,order,last PAIR_MASK_ARG))return 0;
   for(U j=0;j<bytes/24;j++){
    const B *r=p+at+24*bases[j];
    Q where=read64(r);U type=read32(r+8),id=read32(r+12);
    Q addend=read64(r+16);
    if(!(type=types[j]))continue;
#if defined(__riscv)
    if(where&RELOC_ALIGN_MASK(type))return 0;
#else
    if((where&3)||!within(where,4,section_len[codeid]))return 0;
#endif
    U w=width(type);
    if(!w||!within(where,w,section_len[codeid]))return 0;
    where+=section_base[codeid];
    U im=find_import(o,import_index,id);
    if(im<o->nimport&&o->imports[im].weak==2)return 0;
    U fn=find_id(func_id,nfunc,id);
    int inside=(where>=o->entry&&within(where-o->entry,w,o->span))||
     inside_interval(0,func_off,func_size,func_order,nfunc,0,where,w);
    U target=find_id(data_id,ndata,id);
    if(data_address(type)&&target<ndata&&im==o->nimport&&data_reference(o->text+where,type,data_slot[target],data_size[target],addend)&&o->ndatafix<o->rel_cap&&(instruction_address(type)?inside:!read32(o->text+where))){
     o->data_sites[o->ndatafix]=(U)where;o->data_type[o->ndatafix]=type;o->data_targets[o->ndatafix]=data_off[target]+(U)addend;o->data_pool[o->ndatafix++]=data_slot[target];seen|=1u<<(2*data_slot[target]);
    }else if(!addend&&width(type)&&type!=RELOC&&undef[0]&&id==undef[0]&&o->calls_std<o->rel_cap&&
      inside&&(got_pair(type)||call_slot(o->text+where,type))){
     o->stdsite[o->calls_std]=(U)where;o->stdtype[o->calls_std++]=type;seen|=2;
    }else if(!addend&&type!=RELOC&&fn<nfunc&&im==o->nimport&&o->nlocal<o->rel_cap&&inside&&(got_pair(type)||call_slot(o->text+where,type))){
     Fix *f=&o->local[o->nlocal++];f->site=(U)where;f->type=type;f->target=func_off[fn];
    }else if(!addend&&type!=RELOC&&im<o->nimport&&!o->imports[im].data&&o->ncross<o->rel_cap&&inside&&(got_pair(type)||call_slot(o->text+where,type))){
     Fix *f=&o->cross[o->ncross++];f->site=(U)where;f->type=type;f->target=im;f->addend=0;used_imports[im]=1;
    }else if(data_address(type)&&im<o->nimport&&o->imports[im].data&&o->ncross<o->rel_cap&&reference_addend(o->text+where,type,addend)&&(instruction_address(type)?inside:!read32(o->text+where))){
     Fix *f=&o->cross[o->ncross++];f->site=(U)where;f->type=type;f->target=im;f->addend=(U)addend;used_imports[im]=1;
     if(target<ndata)seen|=1u<<(2*data_slot[target]);
    }else return 0;
   }
   rid|=seen;continue;
  }
  /* APP and STANDARD may carry local and additional named cross-object
     calls. Only APP can import the two fixed ABI entry points. */
  Q bytes=read64(s+32);


  if(!prepare_pairs(p+at,(U)(bytes/24),o->code+section_base[codeid],section_len[codeid],p+so,sl/24,codeid,types,bases,order,last PAIR_MASK_ARG))return 0;
  for(U j=0;j<bytes/24;j++){
   const B *r=p+at+24*bases[j];
   Q where=read64(r);
   U id=read32(r+12), k=id==undef[0]?0:1, type=read32(r+8),w=width(type);
   Q addend=read64(r+16);
   if(!(type=types[j]))continue;
   w=width(type);
   if(!w||(where&RELOC_ALIGN_MASK(type))||!within(where,w,section_len[codeid]))return 0;
   where+=section_base[codeid];
   U im=find_import(o,import_index,id),fn=find_id(func_id,nfunc,id),target=find_id(data_id,ndata,id);
   if(im<o->nimport&&o->imports[im].weak==2)return 0;
   int inside=(where>=o->entry&&within(where-o->entry,w,o->span))||
    inside_interval(0,func_off,func_size,func_order,nfunc,0,where,w);
   if(role==APP&&id&&id==undef[k]&&o->nfix<o->rel_cap&&!addend){
    if(type==RELOC){if(read32(o->text+where))return 0;}
    else if(!inside||(!got_pair(type)&&!call_slot(o->text+where,type)))return 0;
    Fix *f=&o->fixes[o->nfix++];f->site=(U)where;f->type=type;f->target=k;
    rid|=1u<<k;
   }else if(!addend&&fn<nfunc&&im==o->nimport&&type!=RELOC&&o->nlocal<o->rel_cap&&inside&&(got_pair(type)||call_slot(o->text+where,type))){
    Fix *f=&o->local[o->nlocal++];f->site=(U)where;f->type=type;f->target=func_off[fn];
   }else if(!addend&&im<o->nimport&&!o->imports[im].data&&type!=RELOC&&o->ncross<o->rel_cap&&inside&&(got_pair(type)||call_slot(o->text+where,type))){
    Fix *f=&o->cross[o->ncross++];f->site=(U)where;f->type=type;f->target=im;f->addend=0;used_imports[im]=1;
   }else if(data_address(type)&&target<ndata&&im==o->nimport&&data_reference(o->text+where,type,data_slot[target],data_size[target],addend)&&o->ndatafix<o->rel_cap&&(instruction_address(type)?inside:!read32(o->text+where))){
    o->data_sites[o->ndatafix]=(U)where;o->data_type[o->ndatafix]=type;o->data_targets[o->ndatafix]=data_off[target]+(U)addend;o->data_pool[o->ndatafix++]=data_slot[target];data_seen|=1u<<(2*data_slot[target]);
   }else if(data_address(type)&&im<o->nimport&&o->imports[im].data&&o->ncross<o->rel_cap&&reference_addend(o->text+where,type,addend)&&(instruction_address(type)?inside:!read32(o->text+where))){
    Fix *f=&o->cross[o->ncross++];f->site=(U)where;f->type=type;f->target=im;f->addend=(U)addend;used_imports[im]=1;
    if(target<ndata)data_seen|=1u<<(2*data_slot[target]);
   }else return 0;
  }
 }
 for(U i=0;i<o->nimport;i++)if(!used_imports[i])return 0;
 return data_only?1:role>=PROVIDER?rid==needed:(rid==(role==APP?3u:0u)&&data_seen==(needed&~2u));
}
/* Classification and archive scanning reuse scratch pieces. Release exact
   previous mappings on every parse attempt, including malformed objects. */
static int parse(const B *p,U n,U role,Piece *o){
 release_piece(o);
 int ok=parse_inner(p,n,role,o);
 release_scratch(o);
 if(!ok)release_piece(o);
 return ok;
}
/* One provider lock can bind an ordered composite object payload. The
   first member owns the fixed ABI export; remaining code or data objects expose
   independently named symbols. All lengths and the whole packet hash
   are checked before linking; no external linker or archive extraction. */
/* Ordinary GNU/BSD ar containers of independently parsed EXTRA ELF objects.
   Archive index metadata is bounded but not used for resolution: the target
   symbol tables are authoritative. Only selected members consume link slots. */
/* The enclosing U32 payload bounds the number of complete ar headers +
   minimum ELF headers, and each export consumes at least one ELF64 symbol
   row. These limits follow the representation, not a candidate quota. */
enum { ARCHIVE_MEMBER_MAX=CAO_ARM_RV_PAYLOAD_MAX/(60u+64u),
       ARCHIVE_KEY_MAX=CAO_ARM_RV_PAYLOAD_MAX/24u };
typedef struct {U off,len;} ArchiveKey;
typedef struct {const B *raw;U len,selected,key_at,key_count;} ArchiveMember;
typedef struct {ArchiveMember *members;ArchiveKey *keys;
 U count,capacity,key_count,key_capacity; Piece scratch;} ArchiveState;
static void *archive_grow(void *old,U *cap,U need,U max,Q unit){
 if(need>*cap){
  if(need>max)return 0;
  Q next=*cap?(Q)*cap*2:16;
  if(next<need)next=need;
  if(next>max)next=max;
  long m=*cap?sc(216,(long)old,(Q)*cap*unit,next*unit,1,0,0):
              sc(222,0,next*unit,3,0x22,-1,0);
  if(m<0)return 0;
  *cap=(U)next;return (void*)m;
 }
 return old;
}
/* Cache only validated, sorted export-name offsets into the immutable
   locked bytes, not full loaded objects or their transient tables. */
static int archive_record(ArchiveState *a,const B *raw,U len){
 if(a->count>=ARCHIVE_MEMBER_MAX||
    a->scratch.nexport>ARCHIVE_KEY_MAX-a->key_count)return 0;
 ArchiveMember *members=archive_grow(a->members,&a->capacity,a->count+1,ARCHIVE_MEMBER_MAX,sizeof(ArchiveMember));
 if(!members)return 0;
 a->members=members;
 U n=a->scratch.nexport;
 if(n){
  ArchiveKey *keys=archive_grow(a->keys,&a->key_capacity,a->key_count+n,ARCHIVE_KEY_MAX,sizeof(ArchiveKey));
  if(!keys)return 0;
  a->keys=keys;
  for(U i=0;i<n;i++){
   const Named *ex=&a->scratch.exports[a->scratch.export_order[i]];
   Q off=(Q)(ex->name-raw);
   if(!within(off,ex->len,len))return 0;
   keys[a->key_count+i]=(ArchiveKey){(U)off,ex->len};
  }
 }
 a->members[a->count++]=(ArchiveMember){raw,len,0,a->key_count,n};
 a->key_count+=n;
 return 1;
}
static int archive_has_export(const ArchiveState *a,const ArchiveMember *m,const Named *key){
 U lo=0,hi=m->key_count;
 while(lo<hi){
  U mid=lo+(hi-lo)/2;const ArchiveKey *x=&a->keys[m->key_at+mid];
  const B *name=m->raw+x->off;
  int cmp=0;
  if(x->len!=key->len)cmp=x->len<key->len?-1:1;
  else for(U i=0;i<x->len;i++)if(name[i]!=key->name[i]){cmp=name[i]<key->name[i]?-1:1;break;}
  if(!cmp)return 1;
  if(cmp<0)lo=mid+1;else hi=mid;
 }
 return 0;
}
static int archive_magic(const B *p,U n){return n>=8&&same(p,(const B*)"!<arch>\n",8);}
static int archive_decimal(const B *p,U n,U *value){
 U i=0,v=0;
 while(i<n&&p[i]>='0'&&p[i]<='9'){
  if(v>(CAO_ARM_RV_PAYLOAD_MAX-(p[i]-'0'))/10)return 0;
  v=v*10+p[i++]-'0';
 }
 if(!i)return 0;
 for(;i<n;i++)if(p[i]!=' ')return 0;
 *value=v;return 1;
}
static int archive_name_is(const B *p,U n,const char *name){
 U k=0;while(name[k])k++;
 return n==k&&same(p,(const B*)name,k);
}
static int archive_bsd_index(const B *p,U n){
 return archive_name_is(p,n,"__.SYMDEF")||archive_name_is(p,n,"__.SYMDEF SORTED")||
        archive_name_is(p,n,"__.SYMDEF_64")||archive_name_is(p,n,"__.SYMDEF_64 SORTED");
}
static int archive_scan(const B *p,U n,ArchiveState *a){
 if(!archive_magic(p,n))return 0;
 U at=8,before=a->count,index=0,long_size=0;const B *long_names=0;
 while(at<n){
  if(!within(at,60,n))return 0;
  const B *h=p+at;U len;
  if(h[58]!='`'||h[59]!='\n'||!archive_decimal(h+48,10,&len))return 0;
  at+=60;
  if(!within(at,len,n))return 0;
  const B *name=h,*obj=p+at;U size=len,end=16;
  while(end&&h[end-1]==' ')end--;
  if(!end)return 0;
  if(archive_name_is(h,end,"//")){
   if(long_names||a->count!=before||!len)return 0;
   long_names=obj;long_size=len;
  }else if(archive_name_is(h,end,"/")||archive_name_is(h,end,"/SYM64/")){
   if(index++||a->count!=before||long_names)return 0;
  }else{
   if(end>3&&same(h,(const B*)"#1/",3)){
    U inline_len;
    if(!archive_decimal(h+3,end-3,&inline_len)||!inline_len||inline_len>size)return 0;
    name=obj;end=0;while(end<inline_len&&name[end])end++;
    for(U j=end;j<inline_len;j++)if(name[j])return 0;
    obj+=inline_len;size-=inline_len;
   }else if(h[0]=='/'){
    U off;
    if(!long_names||!archive_decimal(h+1,end-1,&off)||off>=long_size||
       (off&&(off<2||long_names[off-2]!='/'||long_names[off-1]!='\n')))return 0;
    name=long_names+off;end=0;
    while(end+1<long_size-off&&name[end]!='\n'&&!(name[end]=='/'&&name[end+1]=='\n'))end++;
    if(!end||end+1>=long_size-off||name[end]!='/'||name[end+1]!='\n')return 0;
   }else if(h[end-1]=='/')end--;
   if(archive_bsd_index(name,end)){
    if(index++||a->count!=before||long_names)return 0;
   }else{
    if(!end||size<64)return 0;
    for(U j=0;j<end;j++)if(name[j]<32||name[j]>126||name[j]=='/')return 0;
    if(!parse(obj,size,EXTRA,&a->scratch)||!archive_record(a,obj,size))return 0;
   }
  }
  at+=len;
  if(len&1){if(at==n||p[at]!='\n')return 0;at++;}
 }
 return at==n&&a->count>before;
}
/* Selected objects are independently bounded by the provider payload:
   each consumes at least a CMR1 length plus ELF header (archive members
   consume more). APP and STANDARD have separate CBL3 packets. Piece
   descriptors hold pointers into independent mappings, never this vector. */
enum { PIECE_MAX=CAO_ARM_RV_PAYLOAD_MAX/68u+2 };
typedef struct {Piece *items;U count,capacity;} Selected;
static int append_piece(Selected *v,const B *raw,U len,U role){
 if(v->count>=PIECE_MAX)return 0;
 Piece *items=archive_grow(v->items,&v->capacity,v->count+1,PIECE_MAX,sizeof(Piece));
 if(!items)return 0;
 v->items=items;
 Piece *next=&items[v->count];init_piece(next);
 if(!parse(raw,len,role,next))return 0;
 v->count++;return 1;
}
/* Each pass resolves one previously undefined symbol;
   no member can be chosen twice. Already-defined weak symbols do not
   cause archive extraction; strong duplicates remain errors. */
static int archive_select(Selected *v,ArchiveState *a){
 /* Resolve each selected import once per extraction pass, before visiting
    archive candidates. The original loop was member-major and repeated the
    identical selected-symbol lookup for every unselected candidate.
    Minimise the candidate ordinal over all unresolved strong imports:
    this is exactly the first member that the previous member-major search
    would select. Keep the original order across separate ar containers. */
 if(!a->count)return 1;
 for(;;){
  Piece *pieces=v->items;U count=v->count;
  U first=a->count;
  for(U k=0;k<count&&first;k++)for(U i=0;i<pieces[k].nimport&&first;i++){
   const Named *im=&pieces[k].imports[i];int defined=0;
   if(im->weak==2)continue; /* undefined weak does not select archive members */
   for(U h=0;h<count&&!defined;h++)if(find_export(&pieces[h],im))defined=1;
   if(defined)continue;
   for(U j=0;j<first;j++){
    ArchiveMember *m=&a->members[j];
    if(!m->selected&&archive_has_export(a,m,im)){first=j;break;}
   }
  }
  if(first==a->count)return 1;
  ArchiveMember *m=&a->members[first];
  if(!append_piece(v,m->raw,m->len,EXTRA))return 0;
  m->selected=1;
 }
}
static int provider_bundle(const B *p,U n,Selected *v,ArchiveState *a){
 if(read32(p)!=BUNDLE)return append_piece(v,p,n,PROVIDER);
 U members=read32(p+4),at=8;
 /* Each CMR1 member has a four-byte length and at least 64 bytes.
    Archive containers do not themselves consume Piece slots. Bound the
    declared count by its actual payload; explicit and extracted objects
    use the same growable selected vector. */
 if(members<2||members>(n-8)/68)return 0;
 for(U i=0;i<members;i++){
  if(!within(at,4,n))return 0;
  U len=read32(p+at);at+=4;
  if(len<64||!within(at,len,n))return 0;
  if(i&&archive_magic(p+at,len)){if(!archive_scan(p+at,len,a))return 0;}
  else if(!append_piece(v,p+at,len,i?EXTRA:PROVIDER))return 0;
  at+=len;
 }
 return at==n;
}
static int packet(U role,int mint,Selected *v,ArchiveState *archives){
 B h[REC_SIZE],dig[192];
 if(read_exact(h,mint?16:REC_SIZE))return 0;
 if(read32(h)!=(mint?REQUEST:RECORD))return 0;
 if(!mint&&(read32(h+4)!=MACHINE||read32(h+8)!=role))return 0;
 U o=mint?4:12, a=read32(h+o), b=read32(h+o+4), c=read32(h+o+8);
 if(!a||b!=sizeof trio_contract-1||c<64)return 0;
 /* Source, ABI and object lengths are separate U32 fields; their sum
    and SHA padded indices must not wrap at 4 GiB. Preserve a single
    private snapshot without imposing a fixed source budget. */
 Q n=(Q)a+b+c;long m=sc(222,0,n,3,0x22,-1,0);if(m<0)return 0;
 B *buf=(B*)m,*abi=buf+a,*elf=abi+b; B tail;
 if(read_exact(buf,a)||read_exact(abi,b)||read_exact(elf,c)||!same(abi,trio_contract,b))return 0;
 if(mint&&io(63,0,&tail,1)!=0)return 0;
 hexsha(buf,a,dig);hexsha(abi,b,dig+64);hexsha(elf,c,dig+128);
 if(!mint&&!same(h+24,dig,sizeof dig))return 0;
 if(role==PROVIDER){if(!provider_bundle(elf,c,v,archives))return 0;}else if(!append_piece(v,elf,c,role))return 0;
 if(!mint)return 1;
 write32(h,RECORD);write32(h+4,MACHINE);write32(h+8,role);
 write32(h+12,a);write32(h+16,b);write32(h+20,c);
 return write_exact(h,24)||write_exact(dig,sizeof dig)||write_exact(buf,a)||write_exact(abi,b)||write_exact(elf,c)?-1:1;
}
static void put(B *p,Q x,U n){for(U i=0;i<n;i++)p[i]=(B)(x>>(8*i));}
static int howto(U type,long delta,U *word){
 if(type==RELOC){if(delta < -2147483648l||delta > 2147483647l)return 0;*word=(U)delta;return 1;}
#if defined(__aarch64__)
 if(address_single(type)){
  if(delta<-(1l<<20)||delta>=(1l<<20))return 0;
  U imm=(U)delta&0x1fffff;
  *word|=((imm&3)<<29)|((imm>>2)<<5);return 1;
 }
 if(literal_load(type)){
  if((delta&3)||delta<-(1l<<20)||delta>=(1l<<20)||!literal_size(*word))return 0;
  *word|=(((U)delta>>2)&0x7ffffu)<<5;return 1;
 }
 if(type==280||type==279){
  long limit=type==280?(1l<<20):(1l<<15);
  if((delta&3)||delta<-limit||delta>=limit)return 0;
  U mask=type==280?0x7ffffu:0x3fffu;
  *word|=(((U)delta>>2)&mask)<<5;return 1;
 }
 if((type!=DIRECT&&type!=282)||(delta&3))return 0;
#else
 if(type==16){
  if((delta&1)||delta<-4096||delta>=4096)return 0;
  U off=(U)delta;
  *word|=((off&0x1000)<<19)|((off&0x7e0)<<20)|((off&0x1e)<<7)|((off&0x800)>>4);
  return 1;
 }
 if(type!=DIRECT||(delta&1))return 0;
#endif
 U off=(U)delta;
#if defined(__aarch64__)
 if(delta<-(1l<<27)||delta>=(1l<<27))return 0;
 *word=(type==282?0x14000000u:CALL)|((off>>2)&0x03ffffff);
#else
 if(delta<-(1l<<20)||delta>=(1l<<20))return 0;
 *word=(*word&0xfffu)|((off&0x100000)<<11)|((off&0x7fe)<<20)|((off&0x800)<<9)|((off&0xff000));
#endif
 return 1;
}
static int apply(B *site,U type,long delta){
#if defined(__riscv)
 if(type==44||type==45){
  long limit=type==44?256:2048;
  if((delta&1)||delta<-limit||delta>=limit||!call_slot(site,type))return 0;
  U off=(U)delta,word=read16(site);
  if(type==44)word|=((off&0x100)<<4)|((off&0x18)<<7)|((off&0xc0)>>1)|((off&6)<<2)|((off&0x20)>>3);
  else word|=((off&0x800)<<1)|((off&0x10)<<7)|((off&0x300)<<1)|((off&0x400)>>2)|((off&0x40)<<1)|((off&0x80)>>1)|((off&0xe)<<2)|((off&0x20)>>3);
  put(site,word,2);return 1;
 }
 if(type==18||type==19){
  if((delta&1)||delta< -2147483648l||delta>2147481599l)return 0;
  long hi=(delta+2048)>>12,lo=delta-hi*4096;
  write32(site,read32(site)|((U)hi<<12));
  write32(site+4,read32(site+4)|(((U)lo&0xfff)<<20));
  return 1;
 }
#endif
 U word=read32(site);
 if(!howto(type,delta,&word))return 0;
 write32(site,word);return 1;
}
static int apply_address(B *site,U type,U at,U target){
#if defined(__aarch64__)
 if(literal_load(type)){U access=literal_size(read32(site));if(!access||(target&(access-1)))return 0;}
 if(address_pair(type)){
  long pages=((long)target>>12)-((long)at>>12);
  if(pages<-(1l<<20)||pages>=(1l<<20))return 0;
  U imm=(U)pages&0x1fffff;
  write32(site,read32(site)|((imm&3)<<29)|((imm>>2)<<5));
  U gap=low_offset(type),low=read32(site+gap),access=address_mem_size(low),imm12=target&4095;
  if(access&&(target&(access-1)))return 0;
  if(access)imm12/=access;
  write32(site+gap,low|(imm12<<10));
  return 1;
 }
#else
 if(address_pair(type)){
  long delta=(long)target-at;
  if(delta< -2147483648l||delta>2147481599l)return 0;
  long hi=(delta+2048)>>12,lo=delta-hi*4096;
  U gap=low_offset(type),low=read32(site+gap),access=address_mem_size(low),imm=(U)lo&0xfff;
  if(access&&(target&(access-1)))return 0;
  write32(site,read32(site)|((U)hi<<12));
  write32(site+gap,low|(address_store(low)?((imm&0xfe0)<<20)|((imm&31)<<7):(imm<<20)));
  return 1;
 }
#endif
 if(type==RELOC&&(target&3))return 0;
 return apply(site,type,(long)target-at);
}
static U symbol_rank(const Named *x){return x->weak?1:x->pool==8?2:3;}
static const Named *resolve(const Piece *pieces,U count,const Named *im,U *owner){
 const Named *best=0;
 for(U h=0;h<count;h++){
  const Named *ex=find_export(&pieces[h],im);
  if(!ex)continue;
  if(ex->data!=im->data&&!(ex->data==2&&im->pool==7))return 0;
  if(!best||symbol_rank(ex)>symbol_rank(best)){best=ex;*owner=h;}
 }
 return best;
}
static int write_constant(B *site,const Named *ex,const DataRel *f){
 if(ex->data!=2||!absolute_data(f->type)||ex->value>~(Q)0-f->addend)return 0;
 Q value=ex->value+f->addend;
 if(f->type==ABS32&&value>0xffffffffull)return 0;
 put(site,value,data_width(f->type));return 1;
}
static U named_address(const Named *ex,U owner,const U *base,const U data_offsets[][3]){
 return ex->pool==8?base[2]+ex->at:base[ex->pool]+data_offsets[owner][ex->pool]+ex->at;
}
static int link_trio(Piece *all,U count){
 if(count<3)return 1;
 const Piece *pieces=all;
 /* The selected count is bounded by PIECE_MAX; Q arithmetic avoids
    narrowing the layout allocation. One offset and three data offsets
    per object, allocated only after the final selection. */
 U *offsets=(U*)pool_alloc((Q)count*4*sizeof(U));
 if(!offsets)return 1;
 U (*data_offsets)[3]=(U(*)[3])(offsets+count);
 U code_len=0;
 for(U i=0;i<count;i++){
  U align=pieces[i].align;
  if(!place(&code_len,align,pieces[i].len,&offsets[i]))return 1;
 }
 const Piece *a=&pieces[0],*b=&pieces[1],*c=&pieces[2];
 U std=offsets[1],off=offsets[2];
 /* Two strong definitions or conflicting kinds are always errors.
    Strong definitions prevail over COMMON, then weak; first weak wins. */
 for(U k=0;k<count;k++)for(U j=0;j<pieces[k].nexport;j++)
  for(U h=k+1;h<count;h++){
   const Named *ex=&pieces[k].exports[j],*other=find_export(&pieces[h],ex);
   if(other&&(ex->data!=other->data||(symbol_rank(ex)==3&&symbol_rank(other)==3)))return 1;
  }
 U codeend=LOAD_CODE,codebase;
 if(!place(&codeend,1,code_len,&codebase))return 1;
 U first=codeend;
 U base[3]={0,0,0},size=codeend,phnum=2,rw_mem=0;
 U total[3]={0,0,0},max_align[3]={4,4,4};
 for(U slot=0;slot<3;slot++)for(U k=0;k<count;k++){
  U align=pieces[k].pool_align[slot];
  if(pieces[k].pool_len[slot]){
   if(!place(&total[slot],align,pieces[k].pool_len[slot],&data_offsets[k][slot]))return 1;
   if(align>max_align[slot])max_align[slot]=align;
  }else data_offsets[k][slot]=total[slot];
 }
 /* Coalesce selected COMMON declarations: max size AND alignment.
    Explicit strong writable storage prevails only if it satisfies both.
    The common representative is the first matching declaration. */
 for(U k=0;k<count;k++)for(U j=0;j<all[k].nexport;j++){
  Named *ex=&all[k].exports[j];
  if(ex->pool!=8)continue;
  U earlier=0;
  for(U h=0;h<k;h++){const Named *other=find_export(&all[h],ex);if(other&&other->pool==8)earlier=1;}
  if(earlier)continue;
  U extent=ex->size,align=(U)ex->value,owner=0;
  for(U h=k;h<count;h++){
   const Named *other=find_export(&all[h],ex);
   if(!other||other->pool!=8)continue;
   if(other->size>extent)extent=other->size;
   if(other->value>align)align=(U)other->value;
  }
  const Named *best=resolve(pieces,count,ex,&owner);
  if(!best)return 1;
  if(best->pool!=8){
   if(best->data!=1||(best->pool!=1&&best->pool!=2)||best->size<extent||
      (((Q)data_offsets[owner][best->pool]+best->at)&(align-1)))return 1;
   if(best->pool==2&&align>max_align[2])max_align[2]=align;
   continue;
  }
  if(best!=ex)return 1;
  if(align>max_align[2])max_align[2]=align;
  if(!place(&total[2],align,extent,&ex->at))return 1;
  ex->size=extent;
 }
 if(total[0]||total[1]||total[2]){
  if(!place(&first,PAGE_ALIGN,0,&base[0]))return 1;
 }
 if(total[0]){size=first;if(!place(&size,1,total[0],&base[0]))return 1;phnum++;}
 if(total[1]||total[2]){
  if(!place(&size,PAGE_ALIGN,total[1],&base[1]))return 1;
  rw_mem=total[1];phnum++;
  if(total[2]){
   U end=size;
   if(!place(&end,max_align[2],total[2],&base[2]))return 1;
   rw_mem=end-base[1];
  }
 }
 U rx=phnum>2?first:codeend;
 long m=sc(222,0,size,3,0x22,-1,0);if(m<0)return 1;
 B *p=(B*)m,*code=p+LOAD_CODE;
 write32(p,0x464c457f);p[4]=2;p[5]=1;p[6]=1;
 put(p+16,2,2);put(p+18,MACHINE,2);write32(p+20,1);
 put(p+24,0x400000ull+LOAD_CODE+a->entry,8);put(p+32,64,8);
#if defined(__riscv)
 /* Only selected members contribute flags; skipped archive entries do not. */
 U rvc=0;for(U k=0;k<count;k++)rvc|=pieces[k].rvc;
 write32(p+48,rvc);
#endif
 put(p+52,64,2);put(p+54,56,2);put(p+56,phnum,2);
 write32(p+64,1);write32(p+68,5);
 put(p+80,0x400000,8);put(p+88,0x400000,8);
 put(p+96,rx,8);put(p+104,rx,8);put(p+112,PAGE_ALIGN,8);
 write32(p+120,0x6474e551);write32(p+124,6);put(p+168,16,8);
 for(U k=0;k<count;k++)for(U i=0;i<pieces[k].len;i++)code[offsets[k]+i]=pieces[k].text[i];
 for(U i=0;i<a->nfix;i++){
  const Fix *f=&a->fixes[i];
  long target=f->target==0?(long)std+b->entry:(long)off+c->entry;
  if(!apply_address(code+f->site,f->type,f->site,(U)target))return 1;
 }
 for(U k=0;k<count;k++)for(U i=0;i<pieces[k].nlocal;i++){
  const Fix *f=&pieces[k].local[i];
  if(!apply_address(code+offsets[k]+f->site,f->type,offsets[k]+f->site,offsets[k]+f->target))return 1;
 }
 for(U k=0;k<count;k++)for(U i=0;i<pieces[k].ncross;i++){
  const Fix *f=&pieces[k].cross[i];
  const Named *im=&pieces[k].imports[f->target];
  U h=0,target=0;
  const Named *ex=resolve(pieces,count,im,&h);
  if(!ex||ex->data==2)return 1;
  if(ex->data){
   if(invalid_data_address(f->type)||!data_reference(code+offsets[k]+f->site,f->type,ex->pool,ex->size,f->addend))return 1;
   target=named_address(ex,h,base,data_offsets)+f->addend-LOAD_CODE;
  }else target=offsets[h]+ex->at;
  U at=offsets[k]+f->site;
  if(!apply_address(code+at,f->type,at,target))return 1;
 }
 for(U k=2;k<count;k++)for(U i=0;i<pieces[k].calls_std;i++){
  U at=offsets[k]+pieces[k].stdsite[i];
  if(!apply_address(code+at,pieces[k].stdtype[i],at,std+b->entry))return 1;
 }
 U ph=176;
 for(U k=0;k<2;k++)if(k?rw_mem:total[0]){
  U at=base[k],len=total[k];
  write32(p+ph,1);write32(p+ph+4,k?6:4);put(p+ph+8,at,8);
  put(p+ph+16,0x400000ull+at,8);put(p+ph+24,0x400000ull+at,8);
  put(p+ph+32,len,8);put(p+ph+40,k?rw_mem:len,8);put(p+ph+48,PAGE_ALIGN,8);ph+=56;
  for(U h=0;h<count;h++)for(U i=0;i<pieces[h].pool_len[k];i++)p[at+data_offsets[h][k]+i]=pieces[h].pool[k][i];
 }
 for(U k=0;k<count;k++)for(U i=0;i<pieces[k].ndatafix;i++){
  const Piece *piece=&pieces[k];U slot=piece->data_pool[i];
  U at=offsets[k]+piece->data_sites[i];
  if(!apply_address(code+at,piece->data_type[i],at,base[slot]+data_offsets[k][slot]+piece->data_targets[i]-LOAD_CODE))return 1;
 }
 /* Apply initialized-data PREL32, ABS32 and ABS64 references after copying all data pools.
    Use image-relative addresses for both ends, including cross-role BSS. */
 for(U k=0;k<count;k++)for(U i=0;i<pieces[k].nrel;i++){
  const DataRel *f=&pieces[k].rel[i];
  U at=base[f->slot]+data_offsets[k][f->slot]+f->site,target=0;
  if(f->cross==2){
   if(!write_constant(p+at,&pieces[k].exports[f->target],f))return 1;
   continue;
  }
  if(!f->cross){
   if(f->target_slot==4)target=LOAD_CODE+offsets[k]+f->target;
   else if(f->target_slot==5)target=LOAD_CODE+std+b->entry;
   else if(f->target_slot==6)target=LOAD_CODE+off+c->entry;
   else target=base[f->target_slot]+data_offsets[k][f->target_slot]+f->target+f->addend;
  }else{
   const Named *im=&pieces[k].imports[f->target];U h=0;
   const Named *ex=resolve(pieces,count,im,&h);
   if(!ex){
    if(im->weak!=2||!absolute_data(f->type)||f->addend)return 1;
    /* Distinguish genuinely absent from conflicting symbol kind. */
    for(U j=0;j<count;j++)if(find_export(&pieces[j],im))return 1;
    put(p+at,0,data_width(f->type));continue;
   }
   if(ex->data==2){
    if(!write_constant(p+at,ex,f))return 1;
    continue;
   }
   if(ex->data){
    if(absolute_data(f->type)?f->addend>=ex->size:(ex->size<4||f->addend>ex->size-4))return 1;
    target=named_address(ex,h,base,data_offsets)+f->addend;
   }else{
    if(!absolute_data(f->type)||f->addend)return 1;
    target=LOAD_CODE+offsets[h]+ex->at;
   }
  }
  if(!absolute_data(f->type)&&(target&3))return 1;
  if(absolute_data(f->type)){
   Q address=0x400000ull+target;
   if(f->type==ABS32&&address>0xffffffffull)return 1;
   put(p+at,address,data_width(f->type));
  }
  else if(!apply(p+at,RELOC,(long)target-at))return 1;
 }
 return write_exact(p,size)?2:0;
}
long trio_main(const long *sp){
 Selected selected={0,0,0};Piece scratch;ArchiveState archives;
 archives.members=0;archives.keys=0;archives.count=archives.capacity=archives.key_count=archives.key_capacity=0;
 init_piece(&scratch);init_piece(&archives.scratch);
 if(*sp==2){
  const B *s=(const B*)sp[2];
  const B *x=(const B*)"--author-app",*y=(const B*)"--author-provider";
  const B *z=(const B*)"--author-stdlib";
  U i=0;
  const B *classify=(const B*)"--classify";
  while(s[i]&&classify[i]&&s[i]==classify[i])i++;
  if(!s[i]&&!classify[i]){
   // The classifier has no length header; snapshot a stream with geometric
   // growth instead of a fixed stack buffer. The final byte probe enforces
   // the U32 CBL3 payload representation, not an arbitrary small quota.
   Q cap=4096;U at=0;long m=sc(222,0,cap,3,0x22,-1,0);
   if(m<0)return 1;
   B *raw=(B*)m;
   for(;;){
    if((Q)at==cap){
     if(at==CAO_ARM_RV_PAYLOAD_MAX){B tail;if(io(63,0,&tail,1)!=0)return 1;break;}
     Q next=cap*2;if(next>CAO_ARM_RV_PAYLOAD_MAX)next=CAO_ARM_RV_PAYLOAD_MAX;
     m=sc(216,(long)raw,cap,next,1,0,0);if(m<0)return 1;
     raw=(B*)m;cap=next;
    }
    long n=io(63,0,raw+at,(U)(cap-at));
    if(n<0)return 1;
    if(!n)break;
    at+=(U)n;
   }
   if(at<64)return 1;
   B found=0;
   if(archive_magic(raw,at)){if(!archive_scan(raw,at,&archives))return 1;found=EXTRA;return write_exact(&found,1);}
   for(U k=STANDARD;k<=EXTRA;k++)if(parse(raw,at,k,&scratch)){
    if(found)return 1;
    found=(B)k;
   }
   return !found||write_exact(&found,1);
  }
  i=0;
  while(s[i]&&x[i]&&s[i]==x[i])i++;
  U role=0;
  if(!s[i]&&!x[i])role=APP;
  else{i=0;while(s[i]&&y[i]&&s[i]==y[i])i++;if(!s[i]&&!y[i])role=PROVIDER;}
  if(!role){i=0;while(s[i]&&z[i]&&s[i]==z[i])i++;if(!s[i]&&!z[i])role=STANDARD;}
  if(!role)return 1;
  int result=packet(role,1,&selected,&archives);return result==1?0:result==0?1:2;
 }
 B tail;
 if(*sp!=1||packet(APP,0,&selected,&archives)!=1||packet(STANDARD,0,&selected,&archives)!=1||packet(PROVIDER,0,&selected,&archives)!=1||io(63,0,&tail,1)!=0)return 1;
 if(!archive_select(&selected,&archives))return 1;
 return link_trio(selected.items,selected.count);
}
