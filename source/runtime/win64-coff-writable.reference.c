// SPDX-License-Identifier: MIT
/* Development reference for the native Cao byte-emitter implementation.
 * Canonical AMD64 COFF with .text, optional .rdata, .data and/or .bss.
 * Layout is independent of the caller: provider begins 128 bytes into RX. */
typedef unsigned char B;
typedef unsigned short H;
typedef unsigned int U;
typedef unsigned long long Q;
typedef long long I;
#define MS __attribute__((ms_abi))
#define API(addr,ret,...) (*(ret (MS **)(__VA_ARGS__))(addr))
enum { LIMIT=1048576, SEC_CAP=65534, CWP2=0x32505743 };
typedef struct {U size,raw,rel,nrel,align,off,kind;} Sec;
typedef struct {const B *name;U n,val,sec,kind;} Sym;
static U get(const B *p){return (U)p[0]|(U)p[1]<<8|(U)p[2]<<16|(U)p[3]<<24;}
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
 for(;n<max&&p[n];n++){if(n>=63||!namechar(p[n],n))return 0;}
 if(p==row){if(!n)return 0;for(U j=n;j<8;j++)if(p[j])return 0;}
 else if(n<9||n==max)return 0;
 *name=p;*len=n;return 1;
}
/* Return a fully validated CWP2 allocation, never modify locked input. */
B *win_writable_parse(const B *b,U n){
 if(n<100||n>LIMIT||get16(b)!=0x8664||get(b+16))return 0;
 U ns=get16(b+2),nr=get(b+12),sym=get(b+8);
 if(ns<2||ns>4||!nr||nr>64||!span(20,40*ns,n))return 0;
 Sec s[4];Sym sy[64];zero((B*)s,sizeof s);zero((B*)sy,sizeof sy);
 U raw=20+40*ns,prev=0,tx=0,ro=0,da=0,bs=0;
 for(U i=0;i<ns;i++){
  const B *h=b+20+40*i;U k=section_kind(h),ch=get(h+36),flag=(ch>>20)&15;
  if(!k||k<=prev||(!i&&k!=1)||flag>7||get(h+8)||get(h+12)||get(h+28)||get16(h+34))return 0;
  U bits=ch&0xff0fffff;U want=k==1?0x60000020:k==2?0x40000040:k==3?0xc0000040:0xc0000080;
  if(bits!=want)return 0;prev=k;
  Sec *a=s+i;a->kind=k;a->size=get(h+16);a->raw=get(h+20);a->rel=get(h+24);a->nrel=get16(h+32);a->align=flag?1u<<(flag-1):16;
  if(!a->size||a->size>SEC_CAP||a->nrel>256)return 0;
  if(k==4){if(a->raw||a->rel||a->nrel)return 0;bs=i+1;}
  else {if(a->raw!=raw||!span(raw,a->size,n))return 0;raw+=a->size;}
  if(k==1)tx=i+1;else if(k==2)ro=i+1;else if(k==3)da=i+1;
 }
 if(!tx||(!da&&!bs))return 0;
 for(U i=0;i<ns;i++){Sec *a=s+i;if(a->nrel){if(a->rel!=raw||!span(raw,10*a->nrel,n))return 0;raw+=10*a->nrel;}else if(a->rel)return 0;}
 if(raw!=sym||!span(sym,18*nr+4,n))return 0;
 const B *st=b+sym+18*nr;U sl=get(st);if(sl<4||sl>4096||!span(sym+18*nr,sl,n)||sym+18*nr+sl!=n||st[sl-1])return 0;
 U rx=s[0].size;if(ro){Sec *a=s+ro-1;a->off=up(rx,a->align);rx=a->off+a->size;}
 U rw=up(128+rx,4096)-128,dl=da?s[da-1].size:0,mem=dl;
 if(da)s[da-1].off=rw;
 if(bs){Sec *a=s+bs-1;U at=up(dl,a->align);a->off=rw+at;mem=at+a->size;}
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
   const B *ar=row+18;if(get(ar)!=a->size||get(ar+4)!=a->nrel||(get16(ar+12)&&get16(ar+12)!=sec)||get(ar+14))return 0;
   meta|=1u<<sec;y->kind=1;i++;continue;
  }
  if(cls!=3||aux||(a->kind==1?(typ!=0&&typ!=0x20):typ!=0))return 0;
  if(!symbol_name(row,st,sl,&y->name,&y->n))return 0;
  for(U j=0;j<i;j++)if(sy[j].n==y->n&&identical(sy[j].name,y->name,y->n))return 0;
  y->kind=1;
 }
 if(entry==~0u)return 0;
 /* Validate every relocation before making a publishable carrier. */
 for(U i=0;i<ns;i++){
  Sec *a=s+i;U end=0;
  for(U j=0;j<a->nrel;j++){
   const B *r=b+a->rel+10*j;U at=get(r),idx=get(r+4),typ=get16(r+8);
   if(idx>=nr||sy[idx].kind!=1||typ<4||typ>9||at<end||!span(at,typ,a->size))return 0;
   Sym *y=sy+idx;Sec *t=s+y->sec-1;I target=(I)y->val+(int)get(b+a->raw+at);
   if(target<0||target>=t->size)return 0;end=at+4;
  }
 }
 B *out=API(0x401098,B*,void*,U,U,U)(0,24+rx+dl+1024,0x3000,4);if(!out)return 0;
 put(out,CWP2);put(out+4,entry);put(out+8,rx);put(out+12,dl);put(out+16,mem);put(out+20,0);
 B *payload=out+24;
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
U win_writable_pe(B *h,B *payload,const B *frame){
 U rx=get(frame+8),dl=get(frame+12),mem=get(frame+16);
 if(get(frame)!=CWP2||!rx||rx>2*SEC_CAP+64||dl>SEC_CAP||!mem||mem<dl||mem>2*SEC_CAP+64||get(frame+4)>=rx||get(frame+20))return 0;
 U code=128+rx,cr=up(code,512),pad=cr-code,rva=0x2000+up(code,4096),dr=up(dl,512);
 /* Move initialized bytes past RX file alignment, and zero both pads. */
 for(U i=dl;i;i--)payload[rx+pad+i-1]=payload[rx+i-1];
 zero(payload+rx,pad);zero(payload+rx+pad+dl,dr-dl);
 h[0x86]=3;h[0x87]=0;
 put(h+0xa0,0x400+dr);put(h+0xa4,mem-dl);put(h+0xd0,rva+up(mem,4096));
 B *s=h+0x1d8;zero(s,40);cp(s,(const B*)(dl?".data":".bss"),dl?5:4);
 put(s+8,mem);put(s+12,rva);put(s+16,dr);put(s+20,dl?0x600+cr:0);put(s+36,dl?0xc0000040:0xc0000080);
 return rx+pad+dr;
}
