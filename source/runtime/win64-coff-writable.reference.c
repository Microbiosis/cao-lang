// SPDX-License-Identifier: MIT
/* Development reference for the native Cao byte-emitter implementation.
 * Canonical AMD64 COFF with .text, optional .rdata, .data and/or .bss.
 * One parser handles both CWP1 read-only and CWP2 writable carriers.
 * Layout is independent of the caller: provider begins 128 bytes into RX. */
typedef unsigned char B;
typedef unsigned short H;
typedef unsigned int U;
typedef unsigned long long Q;
typedef long long I;
#define MS __attribute__((ms_abi))
#define API(addr,ret,...) (*(ret (MS **)(__VA_ARGS__))(addr))
enum { CWP1=0x31505743, CWP2=0x32505743, CWP3=0x33505743, CWP4=0x34505743, CWP5=0x35505743, CWP6=0x36505743, CWP7=0x37505743, CWP8=0x38505743, CWP9=0x39505743, CWPA=0x41505743 };

#include "win64-unwind.reference.h"
#define CAO_WIN_FRAME_NO_ENTRY
#include "win64-coff-frame.reference.h"
#include "win64-coff-limits.reference.h"
#include "win64-coff-import-layout.reference.h"
#include "win64-coff-import-index.reference.h"
typedef struct {U size,raw,rel,nrel,align,off,kind;} Sec;
typedef struct {const B *name;U n,val,sec,kind;} Sym;
static U get(const B *p){return (U)p[0]|(U)p[1]<<8|(U)p[2]<<16|(U)p[3]<<24;}
static Q get64(const B *p){return (Q)get(p)|((Q)get(p+4)<<32);}
static U get16(const B *p){return p[0]|(U)p[1]<<8;}
static void put(B *p,U v){for(U i=0;i<4;i++)p[i]=v>>(8*i);}
static void cp(B *d,const B *s,U n){for(U i=0;i<n;i++)d[i]=s[i];}
static void zero(B *p,U n){for(U i=0;i<n;i++)p[i]=0;}
static U up(U n,U a){return (n+a-1)&~(a-1);}
static int span(U p,U n,U size){return p<=size&&n<=size-p;}
static int nameeq(const B *p,const char *s){U i=0;for(;i<8&&s[i];i++)if(p[i]!=(B)s[i])return 0;for(;i<8;i++)if(p[i])return 0;return 1;}
static int identical(const B *p,const B *q,U n){for(U i=0;i<n;i++)if(p[i]!=q[i])return 0;return 1;}
static U section_kind(const B *p){
 if(nameeq(p,".text"))return 1;if(nameeq(p,".rdata"))return 2;
 if(nameeq(p,".data"))return 3;if(nameeq(p,".bss"))return 4;return 0;
}
static int namechar(B b,U i){return b=='_'||(b>='A'&&b<='Z')||(b>='a'&&b<='z')||(i&&b>='0'&&b<='9');}
static int symbol_name(const B *row,const B *st,U sl,const B **name,U *len){
 const B *p=row;U max=8,n=0;
 if(!get(row)){U off=get(row+4);if(off<4||off>=sl||(off>4&&st[off-1]))return 0;p=st+off;max=sl-off;}
 for(;n<max&&p[n];n++){if(!namechar(p[n],n))return 0;}
 if(p==row){if(!n)return 0;for(U j=n;j<8;j++)if(p[j])return 0;}
 else if(n<9||n==max)return 0;
 *name=p;*len=n;return 1;
}
/* Keep source COFF row numbers independent of the exact sorted name
 * index.  No hash collision or row count can change duplicate detection. */
static int name_order(const Sym *a,const Sym *b){
 U n=a->n<b->n?a->n:b->n;
 for(U i=0;i<n;i++)if(a->name[i]!=b->name[i])return a->name[i]<b->name[i]?-1:1;
 return a->n<b->n?-1:a->n>b->n;
}
static void sift_names(const Sym *s,U *idx,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U c=2*root+1;
  if(c+1<n&&name_order(s+idx[c],s+idx[c+1])<0)c++;
  if(name_order(s+idx[root],s+idx[c])>=0)return;
  U x=idx[root];idx[root]=idx[c];idx[c]=x;root=c;
 }
}
static int unique_names(const Sym*s,U*idx,U n){
 for(U i=n/2;i;i--)sift_names(s,idx,i-1,n);
 for(U i=n;i>1;){--i;U x=idx[0];idx[0]=idx[i];idx[i]=x;sift_names(s,idx,0,i);}
 for(U i=1;i<n;i++)if(!name_order(s+idx[i-1],s+idx[i]))return 0;
 return 1;
}
int win_cwp1_valid(U rx){return pe_layout_valid(rx,0,0);}
/* Validate the shared frame shape before any 32-bit PE header arithmetic.
 * ASLR and unwind have actual-sized metadata sections.
 * Exact counts and directory size are validated before output. */
static int writable_shape(U magic,U entry,U rx,U dl,U mem,U count){
 if(entry>=rx||!pe_layout_valid(rx,dl,mem))return 0;
 if(magic==CWP2)return mem&&!count;
 if((magic==CWP3||magic==CWP5||magic==CWP6)&&!pe_feature_layout_valid(rx,dl,mem,12,1))return 0;
 if(magic==CWP3)return count&&count<=((Q)rx+dl)/8;
 if(magic==CWP4)return count&&count<=96&&count%16==0;
 if(magic==CWP5)return count>=19&&count<=((Q)rx+dl)/8+98;
 if(magic==CWP6)return count==4&&rx>=12;
 if(magic==CWP7)return count&&count%16==0;
 if(magic==CWP8)return count>=19;
 if(magic==CWP9)return count>=6;
 if(magic==CWPA)return count>=8;
 return 0;
}
int win_pe_frame_valid(const B *p,U n){
 if(n<13)return 0;
 U magic=get(p),entry=get(p+4),rx=get(p+8);
 if(magic==CWP1)return (Q)rx+12==n&&entry<rx&&win_cwp1_valid(rx);
 if(n<25)return 0;
 U dl=get(p+12),mem=get(p+16),count=get(p+20);
 return (Q)rx+dl+24+4ull*count==n&&writable_shape(magic,entry,rx,dl,mem,count);
}
/* Independent PE-link stdin uses the same exact dynamic snapshot reader
 * as the COFF and lock paths; frame_alloc includes writable tail room. */
B *win_pe_read_stdin(Q fd,U*n){return frame_read(fd,FRAME_MAX,n);}
/* Return a fully validated CWP1 or CWP2 allocation; never modify locked input. */
B *win_coff_parse(const B *b,U n){
 if(n<83||get16(b)!=0x8664||get(b+16))return 0;
 U ns=get16(b+2),nr=get(b+12),sym=get(b+8);
 if(!ns||ns>4||!nr||!span(20,40*ns,n))return 0;
 Sec s[4];zero((B*)s,sizeof s);
 U raw=20+40*ns,prev=0,tx=0,ro=0,da=0,bs=0;
 for(U i=0;i<ns;i++){
  const B *h=b+20+40*i;U k=section_kind(h),ch=get(h+36),flag=(ch>>20)&15;
  if(!k||k<=prev||(!i&&k!=1)||flag>7||get(h+8)||get(h+12)||get(h+28)||get16(h+34))return 0;
  U bits=ch&0xfe0fffff;U want=k==1?0x60000020:k==2?0x40000040:k==3?0xc0000040:0xc0000080;
  if(bits!=want)return 0;prev=k;
  Sec *a=s+i;a->kind=k;a->size=get(h+16);a->raw=get(h+20);a->rel=get(h+24);a->nrel=get16(h+32);a->align=flag?1u<<(flag-1):16;
  if(!a->size)return 0;
  if(k==4){if(a->raw||a->rel||a->nrel||(ch&COFF_RELOC_OVERFLOW))return 0;bs=i+1;}
  else {if(a->raw!=raw||!span(raw,a->size,n))return 0;raw+=a->size;}
  if(k==1)tx=i+1;else if(k==2)ro=i+1;else if(k==3)da=i+1;
 }
 if(!tx)return 0;
 int writable=da||bs;
 /* Preserve the established read-only relocation profile. The single
  * .text image and two-section image extents are separate PE limits,
  * not limits on the bytes occupied by COFF symbols or relocations. */
 if(!writable&&ro&&(!s[0].nrel||s[ro-1].nrel))return 0;
 for(U i=0;i<ns;i++){
  Sec*a=s+i;U skip,bytes;
  if(!coff_reloc_table(b,raw,n,a->rel,a->nrel,get(b+20+40*i+36),&a->nrel,&skip,&bytes))return 0;
  if(bytes){if(a->rel!=raw)return 0;a->rel+=skip;raw+=bytes;}
 }
 if(raw!=sym||!span(sym,4,n)||nr>(n-sym-4)/18)return 0;
 const B *st=b+sym+18*nr;U sl=get(st);if(sl<4||sl!=n-(sym+18*nr)||st[sl-1])return 0;
 /* All offsets and the full table have now been validated. Allocate
  * exactly the rows and independent index; VirtualAlloc zeroes auxiliary
  * row state. Q arithmetic prevents a host-size multiplication wrap. */
 Sym *sy=API(0x401098,Sym*,void*,Q,U,U)(0,(Q)nr*(sizeof(Sym)+sizeof(U)),0x3000,4);
 if(!sy)return 0;U *idx=(U*)(sy+nr),ni=0;
 Q wide_rx=s[0].size;
 if(ro){Sec *a=s+ro-1;Q off=(wide_rx+a->align-1)&~((Q)a->align-1);wide_rx=off+a->size;
  if(off>~0u)return 0;a->off=(U)off;}
 Q dl=da?s[da-1].size:0,wide_mem=dl,bs_off=0;
 if(bs){Sec *a=s+bs-1;bs_off=alignq(dl,a->align);wide_mem=bs_off+a->size;}
 if(!pe_layout_valid(wide_rx,dl,wide_mem))return 0;
 U rx=(U)wide_rx,mem=(U)wide_mem,rw=up(128+rx,4096)-128;
 if(da)s[da-1].off=rw;
 if(bs)s[bs-1].off=rw+(U)bs_off;
 U entry=~0u,meta=0;
 for(U i=0;i<nr;i++){
  const B *row=b+sym+18*i;U sec=get16(row+12),v=get(row+8),typ=get16(row+14),cls=row[16],aux=row[17];
  if(!sec||sec>ns||v>=s[sec-1].size)return 0;
  Sec *a=s+sec-1;Sym *y=sy+i;y->sec=sec;y->val=v;
  if(nameeq(row,"cao_pfn")){
   if(entry!=~0u||sec!=1||typ!=0x20||cls!=2||aux)return 0;entry=v;y->kind=2;continue;
  }
  U k=section_kind(row);
  if(k){
   if(k!=a->kind||v||typ||cls!=3||aux!=1||i+1>=nr||(meta&(1u<<sec)))return 0;
   const B *ar=row+18;if(get(ar)!=a->size||get(ar+4)!=coff_aux_count(a->nrel)||(get16(ar+12)&&get16(ar+12)!=sec)||get(ar+14))return 0;
   meta|=1u<<sec;y->kind=1;i++;continue;
  }
  if(cls!=3||aux||(a->kind==1?(typ!=0&&typ!=0x20):typ!=0))return 0;
  if(!symbol_name(row,st,sl,&y->name,&y->n))return 0;
  idx[ni++]=i;y->kind=1;
 }
 if(entry==~0u||!unique_names(sy,idx,ni))return 0;
 /* Validate every relocation before making a publishable carrier. */
 for(U i=0;i<ns;i++){
  Sec *a=s+i;U end=0;
  for(U j=0;j<a->nrel;j++){
   const B *r=b+a->rel+10*j;U at=get(r),idx=get(r+4),typ=get16(r+8);
   if(idx>=nr||sy[idx].kind!=1||typ<4||typ>9||at<end||!span(at,typ,a->size))return 0;
   Sym *y=sy+idx;Sec *t=s+y->sec-1;I target=(I)y->val+(int)get(b+a->raw+at);
   if(target<0||target>=t->size)return 0;
   I delta=(I)t->off+target-((I)a->off+at+typ);
   if(delta<(-2147483647ll-1)||delta>2147483647ll)return 0;end=at+4;
  }
 }
 U hdr=writable?24:12;
 B *out=API(0x401098,B*,void*,Q,U,U)(0,(Q)hdr+rx+dl+1024,0x3000,4);if(!out)return 0;
 put(out,writable?CWP2:CWP1);put(out+4,entry);put(out+8,rx);
 if(writable){put(out+12,dl);put(out+16,mem);put(out+20,0);}
 B *payload=out+hdr;
 for(U i=0;i<ns;i++){
  Sec *a=s+i;if(a->kind==4)continue;
  B *dest=payload+(a->kind==3?rx:a->off);cp(dest,b+a->raw,a->size);
  for(U j=0;j<a->nrel;j++){const B *r=b+a->rel+10*j;U at=get(r);Sym *y=sy+get(r+4);Sec *t=s+y->sec-1;
   I target=(I)t->off+y->val+(int)get(b+a->raw+at);I delta=target-((I)a->off+at+get16(r+8));put(dest+at,(U)delta);
  }
 }
 return out;
}
/* Stage/direct writer: validate carrier bounds and fixed alignment before
 * emitting a PE. Separate RX and RW section; no file bytes for BSS tail. */
/* The ASLR profile uses an explicit CMX2/CWP3 contract. Only actual
 * image-relative ADDR64 sites are recorded; absolute scalar values and
 * ADDR32NB/REL32 do not require a base relocation. */
/* Consume only canonical fixed-size short-import records. Put the new
 * descriptors, parallel lookup/IAT thunks, DLL names and hint/name strings
 * in reserved zero areas of the existing locked .idata template. */
static U import_len(const B*p,int dll){
 U n=0;for(;n<32&&p[n];n++){
  B c=p[n];
  if(dll){if(!(c>='a'&&c<='z')&&!(n&&c>='0'&&c<='9')&&c!='_'&&c!='-'&&c!='.')return 0;}
  else if(!namechar(c,n))return 0;
 }
 if(!n||n==32)return 0;
 for(U j=n;j<32;j++)if(p[j])return 0;
 if(dll){
  if(n<5||!identical(p+n-4,(const B*)".dll",4))return 0;
  for(U j=0;j<n-4;j++)if(p[j]=='.')return 0;
 }
 return n;
}
static int import_table(B*h,const B*records,U count){
 if(!count||count>96||count%16)return 0;
 U n=count/16,used=0,wide=n>3,dlls[6];
 /* RVA 0x1000 at raw 0x200; output layout remains fixed. */
 B*d=h+0x200;
 if(get(h+0x110)!=0x1000||get(h+0x114)!=60||get(h+0x168)!=0x1080||get(h+0x16c)!=160)return 0;
 for(U i=40;i<120;i++)if(d[i])return 0;
 for(U i=0x120;i<(wide?0x180:0x150);i++)if(d[i])return 0;
 for(U i=0x1a0;i<(wide?0x200:0x1d0);i++)if(d[i])return 0;
 for(U i=wide?0x348:0x350;i<0x400;i++)if(d[i])return 0;
 /* For four to six imports relocate descriptor directory into the tail.
  * Built-in IAT slots and all new thunk RVAs remain fixed; the vacated
  * 128-byte descriptor area stores names with shared DLL strings. */
 U descbase=wide?0x348:0,base=wide?0:0x350,cap=wide?0x80:0xb0;
 if(wide){cp(d+descbase,d,40);zero(d,0x80);put(h+0x110,0x1000+descbase);}
 for(U i=0;i<n;i++){
  const B*r=records+64*i;U ordinal=0,a=0,b=import_len(r+32,1);
  if(r[0]==0xff){ordinal=get16(r+1);if(!ordinal)return 0;for(U j=3;j<32;j++)if(r[j])return 0;}
  else a=import_len(r,0);
  if((!a&&!ordinal)||!b)return 0;
  for(U j=0;j<i;j++)if(identical(records+64*j,r,ordinal?64:32))return 0;
  U hn=ordinal?0:up(a+3,2),dn=up(b+1,2),prior=i;
  if(wide)for(U j=0;j<i;j++)if(identical(records+64*j+32,r+32,32)){prior=j;dn=0;break;}
  if(used+hn+dn>cap)return 0;
  U hint=base+used,dll=prior<i?dlls[prior]:hint+hn,iat=0x120+16*i,ilt=0x1a0+16*i;
  dlls[i]=dll;
  if(dn)cp(d+dll,r+32,b);
  if(ordinal){
   put(d+iat,ordinal);put(d+iat+4,0x80000000u);
   put(d+ilt,ordinal);put(d+ilt+4,0x80000000u);
  }else{
   cp(d+hint+2,r,a);put(d+iat,0x1000+hint);put(d+ilt,0x1000+hint);
  }
  B*desc=d+descbase+40+i*20;put(desc,0x1000+ilt);put(desc+12,0x1000+dll);put(desc+16,0x1000+iat);
  used+=hn+dn;
 }
 put(h+0x114,20*(3+n));put(h+0x16c,160+16*n);
 return 1;
}
/* CWP9/CWPA carry precisely sized records: symbol length, DLL length,
 * ordinal (zero for named), raw non-NUL strings and canonical DWORD
 * padding. CWP7/8 retain their original compact fixed records.
 * The independent writer proves exact bounds, names and uniqueness. */
typedef struct {const B*symbol,*dll;U a,b,ordinal,bytes;} ImportRecord;
static int read_import_record(const B*q,U remaining,int variable,ImportRecord*r){
 if(!variable){
  if(remaining<64)return 0;
  U a=0,b=import_len(q+32,1),ordinal=0;
  if(q[0]==0xff){ordinal=get16(q+1);if(!ordinal)return 0;for(U j=3;j<32;j++)if(q[j])return 0;}
  else a=import_len(q,0);
  if((!a&&!ordinal)||!b)return 0;
  *r=(ImportRecord){q,q+32,a,b,ordinal,64};return 1;
 }
 if(remaining<12)return 0;
 U a=get(q),b=get(q+4),o=get(q+8);
 Q raw=12ull+a+b,bytes=alignq(raw,4);
 if(bytes>remaining||o>65535||(o?a!=0:a==0)||b<5)return 0;
 const B*sym=q+12,*dll=sym+a;
 for(U i=0;i<a;i++)if(!namechar(sym[i],i))return 0;
 if(a>=6&&identical(sym,(const B*)"__imp_",6))return 0;
 for(U i=0;i<b;i++){B c=dll[i];if(!(c>='a'&&c<='z')&&!(i&&c>='0'&&c<='9')&&c!='_'&&c!='-'&&c!='.')return 0;}
 if(!identical(dll+b-4,(const B*)".dll",4))return 0;
 for(U i=0;i<b-4;i++)if(dll[i]=='.')return 0;
 for(U i=(U)raw;i<(U)bytes;i++)if(q[i])return 0;
 *r=(ImportRecord){sym,dll,a,b,o,(U)bytes};return 1;
}
static int expanded_import_plan(const B*r,U n,U bytes,int variable,ImportLayout*p,ImportRecord**out){
 Q strings=0,legacy=0;U at=0,wide=0;
 if(!n||n>bytes/(variable?20:64))return 0;
 ImportKey*k=API(0x401098,ImportKey*,void*,Q,U,U)(0,(Q)n*sizeof(*k),0x3000,4);
 if(!k)return 0;
 ImportRecord*records=API(0x401098,ImportRecord*,void*,Q,U,U)(0,(Q)n*sizeof(*records),0x3000,4);
 if(!records)return 0;
 const B*dlls[6]={0};
 for(U i=0;i<n;i++){
  ImportRecord q;if(!read_import_record(r+at,bytes-at,variable,&q))return 0;
  at+=q.bytes;records[i]=q;
  k[i]=(ImportKey){q.ordinal?q.dll:q.symbol,q.ordinal?q.b:q.a,q.ordinal,i};
  Q hn=q.ordinal?0:alignq((Q)q.a+3,2),dn=alignq((Q)q.b+1,2);
  strings+=hn+dn;legacy+=hn;
  if(q.a>31||q.b>31)wide=1;
  U duplicate=0;
  if(!variable&&n>3&&n<=6){
   for(U j=0;j<i;j++)if(identical(dlls[j],q.dll,32))duplicate=1;
   dlls[i]=q.dll;
  }
  if(!duplicate)legacy+=dn;
 }
 if(at!=bytes)return 0;
 if(variable?!wide:n<=6&&legacy<=(n>3?0x80:0xb0))return 0;
 if(!import_keys_unique(k,n)||!import_layout(n,strings,p))return 0;
 *out=records;return 1;
}
static U expanded_import_pe(B*h,B*payload,const B*frame,B**outpayload){
 U rx=get(frame+8),dl=get(frame+12),mem=get(frame+16),count=get(frame+20),magic=get(frame);
 U both=magic==CWP8||magic==CWPA,variable=magic==CWP9||magic==CWPA,nsite=0,nimp=0,words=0;
 const B*sites=payload+rx+dl,*records;
 if(both){
  nsite=get(sites);nimp=get(sites+4);
  if(!nsite||nsite>((Q)rx+dl)/8||!nimp||count<2ull+nsite)return 0;
  words=count-2-nsite;
  sites+=8;records=sites+4ull*nsite;
 }else if(variable){
  nimp=get(sites);words=count-1;records=sites+4;
 }else{nimp=count/16;words=count;records=sites;}
 if(words>~0u/4||(!variable&&(Q)words!=16ull*nimp))return 0;
 U metadata=4*words;
 ImportLayout p;ImportRecord*views;
 if(!expanded_import_plan(records,nimp,metadata,variable,&p,&views))return 0;
 U relsize=both?pe_dir64_size(sites,nsite):0;
 if((both&&!relsize)||!import_image_valid(&p,rx,dl,mem,relsize))return 0;
 U code=128+rx,cr=up(code,512),dr=up(dl,512),relraw=up(relsize,512);
 U rva=p.text+up(code,4096),end=rva+up(mem,4096),code_rva=p.text+128;
 for(U i=0;i<nsite;i++){
  U at=get(sites+4ull*i),off;
  if(at>=code_rva&&span(at-code_rva,8,rx))off=at-code_rva;
  else if(at>=rva&&span(at-rva,8,dl))off=rx+at-rva;
  else return 0;
  Q target=get64(payload+off);
  if(target<0x400000||target-0x400000>=end)return 0;
  U addr=(U)(target-0x400000);
  if(!((addr>=code_rva&&addr-code_rva<rx)||(addr>=rva&&addr-rva<mem)))return 0;
 }
 Q output=(Q)p.raw+cr+dr+relraw;
 if(output>~0u)return 0;
 B*d=API(0x401098,B*,void*,Q,U,U)(0,output,0x3000,4);
 if(!d)return 0;
 /* VirtualAlloc is zero initialized: all terminators and file padding
  * are implicit; copy only the original known SDK names and rewrite
  * their actual thunk pointers, leaving the ABI slots at 0x1080. */
 B*old=h+0x200;
 if(get(h+0x110)!=0x1000||get(h+0x114)!=60||get(h+0x168)!=0x1080||get(h+0x16c)!=160)return 0;
 cp(d+p.names,old+0x180,32);cp(d+p.names+32,old+0x2a0,168);
 for(U i=0;i<160;i+=8){
  U name=get(old+0x80+i);
  if(name){if(name<0x12a0||name>=0x1348)return 0;
   U moved=0x1000+p.names+32+name-0x12a0;
   put(d+0x80+i,moved);put(d+p.ilt+i,moved);
  }
 }
 for(U i=0;i<2;i++){
  B*desc=d+p.desc+20*i;U slot=get(old+20*i+16),name=get(old+20*i+12);
  if(slot<0x1080||slot>=0x1120||name<0x1180||name>=0x11a0)return 0;
  put(desc,0x1000+p.ilt+slot-0x1080);put(desc+12,0x1000+p.names+name-0x1180);put(desc+16,slot);
 }
 U at=p.names+200;
 for(U i=0;i<nimp;i++){
  /* The independently validated immutable view preserves row order;
   * never scan the same (possibly huge) strings a second time. */
  ImportRecord q=views[i];
  U hint=at;
  if(!q.ordinal){cp(d+at+2,q.symbol,q.a);at+=(U)alignq((Q)q.a+3,2);}
  U dll=at;cp(d+at,q.dll,q.b);at+=(U)alignq((Q)q.b+1,2);
  U slot=0x120+16*i,ilt=p.ilt+160+16*i;
  U value=q.ordinal?q.ordinal:0x1000+hint;
  put(d+slot,value);put(d+ilt,value);
  if(q.ordinal){put(d+slot+4,0x80000000);put(d+ilt+4,0x80000000);}
  B*desc=d+p.desc+40+20*i;
  put(desc,0x1000+ilt);put(desc+12,0x1000+dll);put(desc+16,0x1000+slot);
 }
 if(at!=p.size)return 0;
 B*stub=d+p.raw;cp(stub,h+0x600,128);cp(stub+128,payload,rx);cp(stub+cr,payload+rx,dl);
 if(both){
  const B abs_exit[]={0xff,0x14,0x25,0xa8,0x10,0x40,0};U found=0;
  for(U i=0;i+7<=128;i++)if(identical(stub+i,abs_exit,7)){
   stub[i+1]=0x15;put(stub+i+2,0x10a8u-(p.text+i+6));stub[i+6]=0x90;found++;i+=6;
  }
  if(!found||found>2)return 0;
  B*rel=stub+cr+dr;U used=0;
  for(U i=0;i<nsite;){
   U page=get(sites+4ull*i)&~4095u,start=used;put(rel+used,page);used+=8;
   do{U v=0xa000|(get(sites+4ull*i)&4095);rel[used++]=(B)v;rel[used++]=(B)(v>>8);i++;}
   while(i<nsite&&(get(sites+4ull*i)&~4095u)==page);
   if((used-start)&3)used+=2;
   put(rel+start+4,used-start);
  }
  if(used!=relsize)return 0;
 }
 /* Use a 1024-byte header; the new .idata and stub are in the
  * exact allocated output payload. Code and data RVAs were planned
  * by the producer using the same independently recomputed extent. */
 zero(h+0x200,0x200);put(h+0xd4,0x400);put(h+0x904,0x400);
 put(h+0x110,0x1000+p.desc);put(h+0x114,20*(3+nimp));
 put(h+0x168,0x1080);put(h+0x16c,160+16*nimp);
 put(h+0x190,p.size);put(h+0x198,p.raw);put(h+0x19c,0x400);
 put(h+0xa8,p.text);put(h+0xac,p.text);
 put(h+0x1b8,code);put(h+0x1bc,p.text);put(h+0x1c0,cr);put(h+0x1c4,0x400+p.raw);
 put(h+0x9c,cr);put(h+0xa0,p.raw+dr+relraw);put(h+0xa4,mem-dl);
 h[0x86]=2+(mem!=0)+both;h[0x87]=0;
 B*s=h+0x1d8;
 if(mem){
  zero(s,40);cp(s,(const B*)(dl?".data":".bss"),dl?5:4);
  put(s+8,mem);put(s+12,rva);put(s+16,dr);put(s+20,dl?0x400+p.raw+cr:0);put(s+36,dl?0xc0000040:0xc0000080);s+=40;
 }
 if(both){
  zero(s,40);cp(s,(const B*)".reloc",6);put(s+8,relsize);put(s+12,end);
  put(s+16,relraw);put(s+20,0x400+p.raw+cr+dr);put(s+36,0x42000040);
  h[0x96]&=~1u;h[0xde]|=0x60;put(h+0x130,end);put(h+0x134,relsize);
 }
 put(h+0xd0,end+up(relsize,4096));*outpayload=d;return (U)output;
}
/* The procedure table has its own read-only PE section. Preserve the
 * existing RX-relative code/xdata RVAs and the originally planned RW
 * base; the table has no program-visible symbols and can move after RW. */
static U unwind_pe(B*h,B*payload,U rx,U dl,U mem,U ps){
 U pn=rx-ps,code=128+ps,cr=up(code,512),pad=cr-code,dr=up(dl,512),pr=up(pn,512);
 U rw_rva=0x2000+up(128+rx,4096),pdata_rva=rw_rva+up(mem,4096);
 U dest=ps+pad;
 /* Both rotations preserve the exact initialized bytes. Save the
  * smaller actual contribution; a BSS-only image needs no scratch.
  * Three raw alignment pads fit within the explicit frame tail. */
 if((Q)dest+dr+pr>(Q)rx+dl+16+4096)return 0;
 if(dl<=pn){
  B*data=0;
  if(dl){data=API(0x401098,B*,void*,Q,U,U)(0,dl,0x3000,4);if(!data)return 0;cp(data,payload+rx,dl);}
  if(dest+dr>ps)for(U i=pn;i;i--)payload[dest+dr+i-1]=payload[ps+i-1];
  if(dl)cp(payload+dest,data,dl);
 }else{
  B*rows=API(0x401098,B*,void*,Q,U,U)(0,pn,0x3000,4);if(!rows)return 0;
  cp(rows,payload+ps,pn);
  if(dest>rx){for(U i=dl;i;i--)payload[dest+i-1]=payload[rx+i-1];}
  else for(U i=0;i<dl;i++)payload[dest+i]=payload[rx+i];
  cp(payload+dest+dr,rows,pn);
 }
 zero(payload+ps,pad);zero(payload+dest+dl,dr-dl);
 zero(payload+dest+dr+pn,pr-pn);
 /* Four section descriptors may not fit in the original 512-byte
    header. Move raw .idata and its provider-call stub, not the RVAs. */
 for(U i=0x480;i;i--)h[0x400+i-1]=h[0x200+i-1];
 zero(h+0x200,0x200);
 put(h+0xd4,0x400);put(h+0x19c,0x400);put(h+0x1c4,0x800);put(h+0x904,0x880);
 put(h+0x1b8,code);put(h+0x1c0,cr);put(h+0x9c,cr);
 h[0x86]=mem?4:3;h[0x87]=0;
 put(h+0xa0,0x400+dr+pr);put(h+0xa4,mem-dl);put(h+0xd0,pdata_rva+up(pn,4096));
 B*s=h+0x1d8;
 if(mem){
  zero(s,40);cp(s,(const B*)(dl?".data":".bss"),dl?5:4);
  put(s+8,mem);put(s+12,rw_rva);put(s+16,dr);put(s+20,dl?0x800+cr:0);put(s+36,dl?0xc0000040:0xc0000080);s+=40;
 }
 zero(s,40);cp(s,(const B*)".pdata",6);put(s+8,pn);put(s+12,pdata_rva);put(s+16,pr);
 put(s+20,0x800+cr+dr);put(s+36,0x40000040);
 put(h+0x120,pdata_rva);put(h+0x124,pn);
 return dest+dr+pr;
}
U win_writable_pe(B *h,B *payload,const B *frame,B**outpayload){
 U rx=get(frame+8),dl=get(frame+12),mem=get(frame+16),count=get(frame+20),magic=get(frame);
 int unwind=magic==CWP6,both=magic==CWP5,aslr=magic==CWP3||both, imports=magic==CWP4||both;
 if(!writable_shape(magic,get(frame+4),rx,dl,mem,count))return 0;
 if(magic==CWP7||magic==CWP8||magic==CWP9||magic==CWPA)return expanded_import_pe(h,payload,frame,outpayload);
 const B*tail=payload+rx+dl;
 U tail_count=count;*outpayload=payload;
 if(unwind){
  U code=get(tail),xs=get(tail+4),xn=get(tail+8),ps=get(tail+12);
  if(get(frame+4)>=code||!pe_unwind_layout_valid(rx,dl,mem,ps)||!uw_table(payload,rx,code,xs,xn,ps)||get(h+0x120)||get(h+0x124))return 0;
  return unwind_pe(h,payload,rx,dl,mem,ps);
 }
 if(both){
  U nsite=get(tail),nimp=get(tail+4);
  if(!nsite||nsite>((Q)rx+dl)/8||!nimp||nimp>6||(Q)count!=2ull+nsite+16ull*nimp)return 0;
  tail+=8;
  if(!import_table(h,tail+4*nsite,16*nimp))return 0;
  count=nsite;
 }else if(imports&&!import_table(h,tail,count))return 0;
 U code=128+rx,cr=up(code,512),pad=cr-code,rva=0x2000+up(code,4096),dr=up(dl,512),end=rva+up(mem,4096);
 U relsize=0,relraw=0;B*relbuf=0,*original=payload;
 if(aslr){
  relsize=pe_dir64_size(tail,count);
  if(!relsize||!pe_feature_layout_valid(rx,dl,mem,relsize,1))return 0;
  relraw=up(relsize,512);
  for(U i=0;i<count;i++){
   U at=get(tail+4*i),off;
   if(at>=0x2080&&span(at-0x2080,8,rx))off=at-0x2080;
   else if(at>=rva&&span(at-rva,8,dl))off=rx+at-rva;
   else return 0;
   Q target=get64(payload+off);
   if(target<0x400000||target-0x400000>=end)return 0;
   U addr=(U)(target-0x400000);
   if(!((addr>=0x2080&&addr-0x2080<rx)||(addr>=rva&&addr-rva<mem)))return 0;
  }
  /* Encode before moving payload: the sorted claims still live in
   * the immutable input tail. If actual output exceeds the guaranteed
   * frame tail room, allocate exactly the final payload, not a fixed
   * relocation scratch window. Otherwise only allocate the directory. */
  U bytes=rx+pad+dr;
  Q output=(Q)bytes+relraw,available=(Q)rx+dl+4ull*tail_count+4096;
  if(output>~0u)return 0;
  if(output>available){
   payload=API(0x401098,B*,void*,Q,U,U)(0,output,0x3000,4);
   if(!payload)return 0;
   relbuf=payload+bytes;
  }else{
   relbuf=API(0x401098,B*,void*,Q,U,U)(0,relraw,0x3000,4);
   if(!relbuf)return 0;
  }
  U used=0;
  for(U i=0;i<count;){
   U page=get(tail+4ull*i)&~4095u,at=used;put(relbuf+used,page);used+=8;
   do{U v=0xa000|(get(tail+4ull*i)&4095);relbuf[used++]=(B)v;relbuf[used++]=(B)(v>>8);i++;}
   while(i<count&&(get(tail+4ull*i)&~4095u)==page);
   if((used-at)&3){relbuf[used++]=0;relbuf[used++]=0;}
   put(relbuf+at+4,used-at);
  }
  if(used!=relsize)return 0;
  zero(relbuf+used,relraw-used);
  // Rewrite the known exit calls in the built-in stub, not user code.
  // Keep the original seven-byte extent (RIP-relative indirect call + NOP).
  B *stub=h+0x600;const B abs_exit[]={0xff,0x14,0x25,0xa8,0x10,0x40,0};
  U found=0;
  for(U i=0;i+7<=128;i++)if(identical(stub+i,abs_exit,7)){
   stub[i+1]=0x15;put(stub+i+2,0x10a8u-(0x2000+i+6));stub[i+6]=0x90;found++;i+=6;
  }
  if(!found||found>2)return 0;
  // Four section headers need more than the original 0x200 header.
  // Move the existing .idata raw bytes and the complete 128-byte stub;
  // RVAs and IAT slots do not move. Fixed images retain their old bytes.
  for(U i=0x480;i;i--)h[0x400+i-1]=h[0x200+i-1];
  zero(h+0x200,0x200);
  put(h+0xd4,0x400);put(h+0x19c,0x400);put(h+0x1c4,0x800);
  put(h+0x904,0x880);
 }
 /* Move initialized bytes past RX file alignment, and zero both pads. */
 if(payload!=original){cp(payload,original,rx);cp(payload+rx+pad,original+rx,dl);}
 else for(U i=dl;i;i--)payload[rx+pad+i-1]=payload[rx+i-1];
 zero(payload+rx,pad);zero(payload+rx+pad+dl,dr-dl);*outpayload=payload;
 h[0x86]=mem?3:2;h[0x87]=0;
 put(h+0xa0,0x400+dr);put(h+0xa4,mem-dl);put(h+0xd0,end);
 B *s=h+0x1d8;
 if(mem){
  zero(s,40);cp(s,(const B*)(dl?".data":".bss"),dl?5:4);
  put(s+8,mem);put(s+12,rva);put(s+16,dr);put(s+20,dl?(aslr?0x800:0x600)+cr:0);put(s+36,dl?0xc0000040:0xc0000080);s+=40;
 }
 U bytes=rx+pad+dr;
 if(!aslr)return bytes;
 /* Exact allocated or scratch directory, previously encoded. */
 B*rel=payload+bytes;if(rel!=relbuf)cp(rel,relbuf,relraw);
 U used=relsize,raw=relraw;
 zero(s,40);cp(s,(const B*)".reloc",6);
 put(s+8,used);put(s+12,end);put(s+16,raw);put(s+20,0x800+cr+dr);put(s+36,0x42000040);
 h[0x86]++;h[0x96]&=~1u;h[0xde]|=0x60; // clear RELOCS_STRIPPED, HIGH_ENTROPY_VA/DYNAMIC_BASE
 put(h+0x130,end);put(h+0x134,used);
 put(h+0xa0,0x400+dr+raw);put(h+0xd0,end+up(used,4096));
 return bytes+raw;
}
