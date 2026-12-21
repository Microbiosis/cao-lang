// SPDX-License-Identifier: MIT
/* Development reference. The distributed executable is reconstructed by Cao. */
#include "linux-armrv-bound-lock.reference.c"

enum { LIMIT_OBJ=65536, LIMIT_TEXT=4096, LIMIT_SRC=65536, APP=1, STANDARD=2, PROVIDER=3,
       REQUEST=0x33494243, RECORD=0x334c4243, REC_SIZE=216, LOAD_CODE=4096, MAX_CALLS=16 };
#if defined(__aarch64__)
enum { MACHINE=183, RELOC=261, DIRECT=283, CALL=0x94000000, PAGE_ALIGN=65536 };
#else
enum { MACHINE=243, RELOC=57, DIRECT=17, CALL=0x000000ef, PAGE_ALIGN=4096 };
#endif

static const B trio_contract[]="cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n";
typedef struct { U site,type,target; } Fix;
typedef struct {const B *text,*ro; U rolen, rosite, calls_std, stdsite, stdtype,
    len, align, entry, span, nfix; Fix fixes[MAX_CALLS];} Piece;
static U width(U type){
#if defined(__riscv)
 if(type==18||type==19)return 8; /* non-relaxable CALL / CALL_PLT */
#endif
 return type==DIRECT||type==RELOC?4:0;
}
static int call_slot(const B *text,U type){
 if(type==DIRECT)return read32(text)==CALL;
#if defined(__riscv)
 if(type==18||type==19)return read32(text)==0x00000097&&read32(text+4)==0x000080e7;
#endif
 return 0;
}
static int intersects(U a,U al,U b,U bl){return a<b+bl&&b<a+al;}
static int named(const B *tab,Q n,U at,const B *key,U size){
 return within(at,size,n)&&same(tab+at,key,size);
}
static int parse(const B *p,U n,U role,Piece *o){
 if(!acceptable(p,n,MACHINE)||read32(p+48)||read16(p+52)!=64||read16(p+58)!=64||
    read64(p+32)||read16(p+56))return 0;
 Q base=read64(p+40);
 U count=read16(p+60),tid=0,ro_id=0,syid=0,rid=0;
 o->rolen=0;o->calls_std=0;o->nfix=0;
 if(count<3||count>256||!within(base,64ull*count,n))return 0;
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i);
  Q flags=read64(s+8),len=read64(s+32); U kind=read32(s+4);
  if((flags&2)&&len){Q a=read64(s+48);
   if(role==PROVIDER&&kind==1&&flags==2){
    if(ro_id||len!=4||a!=4||!within(read64(s+24),len,n))return 0;
    ro_id=i;o->ro=p+read64(s+24);o->rolen=(U)len;continue;
   }
   if(tid||kind!=1||flags!=6||len>LIMIT_TEXT||a<4||a>64||(a&(a-1))||
      !within(read64(s+24),len,n))return 0;
   tid=i;o->text=p+read64(s+24);o->len=(U)len;o->align=(U)a;
  }
  if(kind==2){if(syid)return 0;syid=i;}
 }
 if(!tid||!syid)return 0;
 const B *sy=section(p,base,count,syid);
 const B *strings=section(p,base,count,read32(sy+40));
 Q so=read64(sy+24),sl=read64(sy+32);
 if(!strings||read32(strings+4)!=3||sl%24||sl<48||read64(sy+56)!=24||
    !within(so,sl,n))return 0;
 Q no=read64(strings+24),nl=read64(strings+32);
 if(!nl||!within(no,nl,n)||p[no]||p[no+nl-1])return 0;
 U start=0, def=0, bias=0, undef[2]={0,0};
 for(U i=1;i<sl/24;i++){
  const B *s=p+so+24*i;
  U key=read32(s),kind=s[4],idx=read16(s+6);
  Q at=read64(s+8),sz=read64(s+16);
  if(key>=nl)return 0;
  int is_start=named(p+no,nl,key,(const B*)"_start",7);
  int is_provider=named(p+no,nl,key,(const B*)"provider",9);
  int is_std=named(p+no,nl,key,(const B*)"cao_number_uadd",16);
  if(named(p+no,nl,key,(const B*)"cao_provider_bias",18)){
   if(!ro_id||bias||idx!=ro_id||kind!=0x11||s[5]||at||sz!=4)return 0;
   bias=i;continue;
  }
  U ext=is_std?0:1;
  if(!is_start&&!is_provider&&!is_std){
   if((kind>>4)!=0)return 0; /* only the known external names */
   continue;
  }
  if(s[5])return 0;
  if(!idx){
   if(is_start||(role!=APP&&(role!=PROVIDER||!is_std))||undef[ext]||at||sz||(kind!=0x10&&kind!=0x12))return 0;
   undef[ext]=i;continue;
  }
  if(idx!=tid||kind!=0x12||!sz||(at&3)||!within(at,sz,o->len))return 0;
  if(is_start){if(role!=APP||start)return 0;start=i;}
  else{if(role!=(is_std?STANDARD:PROVIDER)||def)return 0;def=i;}
  o->entry=(U)at;o->span=(U)sz;
 }
 if((role==APP&&(!start||!undef[0]||!undef[1]||def))||(role!=APP&&(!def||start||(role!=PROVIDER&&undef[0])||undef[1])))return 0;
 if(ro_id&&!bias)return 0;
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i); U kind=read32(s+4);
  if((kind!=4&&kind!=9)||!read64(s+32))continue;
  if(read32(s+44)!=tid)return 0;
  Q at=read64(s+24);
  if(role==PROVIDER){
   U expected=(ro_id?1:0)+(undef[0]?1:0), seen=0;
   if(rid||!expected||kind!=4||read32(s+40)!=syid||read64(s+32)!=24ull*expected||
      read64(s+56)!=24||!within(at,24ull*expected,n))return 0;
   for(U j=0;j<expected;j++){
    const B *r=p+at+24*j;
    Q where=read64(r);U type=read32(r+8),id=read32(r+12);
    if((where&3)||!within(where,4,o->len)||read64(r+16))return 0;
    if(type==RELOC&&ro_id&&id==bias&&!(seen&1)&&!read32(o->text+where)){
     if((seen&2)&&intersects((U)where,4,o->stdsite,width(o->stdtype)))return 0;
     o->rosite=(U)where;seen|=1;
    }else if(width(type)&&type!=RELOC&&undef[0]&&id==undef[0]&&!(seen&2)&&
      where>=o->entry&&within(where-o->entry,width(type),o->span)&&call_slot(o->text+where,type)){
     if((seen&1)&&intersects((U)where,width(type),o->rosite,4))return 0;
     o->stdsite=(U)where;o->stdtype=type;seen|=2;
    }else return 0;
   }
   if(seen!=((ro_id?1u:0u)|(undef[0]?2u:0u)))return 0;
   o->calls_std=(seen>>1);rid=seen;continue;
  }
  Q bytes=read64(s+32);
  if(role!=APP||rid||kind!=4||read32(s+40)!=syid||bytes<48||bytes%24||
     bytes>24ull*MAX_CALLS||read64(s+56)!=24||!within(at,bytes,n))return 0;
  for(U j=0;j<bytes/24;j++){
   const B *r=p+at+24*j;
   Q where=read64(r);
   U id=read32(r+12), k=id==undef[0]?0:1, type=read32(r+8),w=width(type);
   if(!w||(where&3)||!within(where,w,o->len)||id!=undef[k]||read64(r+16))return 0;
   if(type==RELOC){
    if(read32(o->text+where))return 0;
   }else if(where<o->entry||!within(where-o->entry,w,o->span)||!call_slot(o->text+where,type))return 0;
   for(U prev=0;prev<o->nfix;prev++){
    const Fix *f=&o->fixes[prev];
    if(intersects((U)where,w,f->site,width(f->type)))return 0;
   }
   Fix *f=&o->fixes[o->nfix++];f->site=(U)where;f->type=type;f->target=k;
   rid|=1u<<k;
  }
 }
 return role==APP?rid==3:rid==((ro_id?1u:0u)|(undef[0]?2u:0u));
}
static int packet(U role,int mint,Piece *piece){
 B h[REC_SIZE],dig[192];
 if(read_exact(h,mint?16:REC_SIZE))return 0;
 if(read32(h)!=(mint?REQUEST:RECORD))return 0;
 if(!mint&&(read32(h+4)!=MACHINE||read32(h+8)!=role))return 0;
 U o=mint?4:12, a=read32(h+o), b=read32(h+o+4), c=read32(h+o+8);
 if(!a||a>LIMIT_SRC||b!=sizeof trio_contract-1||c<64||c>LIMIT_OBJ)return 0;
 U n=a+b+c;long m=sc(222,0,n,3,0x22,-1,0);if(m<0)return 0;
 B *buf=(B*)m,*abi=buf+a,*elf=abi+b; B tail;
 if(read_exact(buf,n)||!same(abi,trio_contract,b))return 0;
 if(mint&&io(63,0,&tail,1)!=0)return 0;
 hexsha(buf,a,dig);hexsha(abi,b,dig+64);hexsha(elf,c,dig+128);
 if(!mint&&!same(h+24,dig,sizeof dig))return 0;
 if(!parse(elf,c,role,piece))return 0;
 if(!mint)return 1;
 write32(h,RECORD);write32(h+4,MACHINE);write32(h+8,role);
 write32(h+12,a);write32(h+16,b);write32(h+20,c);
 return write_exact(h,24)||write_exact(dig,sizeof dig)||write_exact(buf,n)?-1:1;
}
static void put(B *p,Q x,U n){for(U i=0;i<n;i++)p[i]=(B)(x>>(8*i));}
static int howto(U type,long delta,U *word){
 if(type==RELOC){if(delta < -2147483648l||delta > 2147483647l)return 0;*word=(U)delta;return 1;}
 if(type!=DIRECT||(delta&3))return 0;
 U off=(U)delta;
#if defined(__aarch64__)
 if(delta<-(1l<<27)||delta>=(1l<<27))return 0;
 *word=CALL|((off>>2)&0x03ffffff);
#else
 if(delta<-(1l<<20)||delta>=(1l<<20))return 0;
 *word=CALL|((off&0x100000)<<11)|((off&0x7fe)<<20)|((off&0x800)<<9)|((off&0xff000));
#endif
 return 1;
}
static int apply(B *site,U type,long delta){
#if defined(__riscv)
 if(type==18||type==19){
  if((delta&3)||delta< -2147483648l||delta>2147481599l)return 0;
  long hi=(delta+2048)>>12,lo=delta-hi*4096;
  write32(site,0x00000097|((U)hi<<12));
  write32(site+4,0x000080e7|(((U)lo&0xfff)<<20));
  return 1;
 }
#endif
 U word;
 if(!howto(type,delta,&word))return 0;
 write32(site,word);return 1;
}
static int link_trio(const Piece *a,const Piece *b,const Piece *c){
 U std=(a->len+b->align-1)&~(b->align-1);
 U off=(std+b->len+c->align-1)&~(c->align-1);
 U codeend=LOAD_CODE+off+c->len;
 U robase=(codeend+PAGE_ALIGN-1)&~(PAGE_ALIGN-1);
 U size=c->rolen?robase+c->rolen:codeend;
 long m=sc(222,0,size,3,0x22,-1,0);if(m<0)return 1;
 B *p=(B*)m,*code=p+LOAD_CODE;
 write32(p,0x464c457f);p[4]=2;p[5]=1;p[6]=1;
 put(p+16,2,2);put(p+18,MACHINE,2);write32(p+20,1);
 put(p+24,0x400000ull+LOAD_CODE+a->entry,8);put(p+32,64,8);
 put(p+52,64,2);put(p+54,56,2);put(p+56,c->rolen?3:2,2);
 write32(p+64,1);write32(p+68,5);
 put(p+80,0x400000,8);put(p+88,0x400000,8);
 put(p+96,c->rolen?robase:size,8);put(p+104,c->rolen?robase:size,8);put(p+112,PAGE_ALIGN,8);
 write32(p+120,0x6474e551);write32(p+124,6);put(p+168,16,8);
 for(U i=0;i<a->len;i++)code[i]=a->text[i];
 for(U i=0;i<b->len;i++)code[std+i]=b->text[i];
 for(U i=0;i<c->len;i++)code[off+i]=c->text[i];
 for(U i=0;i<a->nfix;i++){
  const Fix *f=&a->fixes[i];
  long target=f->target==0?(long)std+b->entry:(long)off+c->entry;
  if(!apply(code+f->site,f->type,target-f->site))return 1;
 }
 if(c->calls_std&&!apply(code+off+c->stdsite,c->stdtype,(long)std+b->entry-(long)off-c->stdsite))return 1;
 if(c->rolen){
  write32(p+176,1);write32(p+180,4);put(p+184,robase,8);
  put(p+192,0x400000ull+robase,8);put(p+200,0x400000ull+robase,8);
  put(p+208,c->rolen,8);put(p+216,c->rolen,8);put(p+224,PAGE_ALIGN,8);
  write32(code+off+c->rosite,robase-(LOAD_CODE+off+c->rosite));
  for(U i=0;i<c->rolen;i++)p[robase+i]=c->ro[i];
 }
 return write_exact(p,size)?2:0;
}
long trio_main(const long *sp){
 Piece a,b,c;
 if(*sp==2){
  const B *s=(const B*)sp[2];
  const B *x=(const B*)"--author-app",*y=(const B*)"--author-provider";
  const B *z=(const B*)"--author-stdlib";
  U i=0;
  while(s[i]&&x[i]&&s[i]==x[i])i++;
  U role=0;
  if(!s[i]&&!x[i])role=APP;
  else{i=0;while(s[i]&&y[i]&&s[i]==y[i])i++;if(!s[i]&&!y[i])role=PROVIDER;}
  if(!role){i=0;while(s[i]&&z[i]&&s[i]==z[i])i++;if(!s[i]&&!z[i])role=STANDARD;}
  if(!role)return 1;
  int result=packet(role,1,&a);return result==1?0:result==0?1:2;
 }
 B tail;
 if(*sp!=1||packet(APP,0,&a)!=1||packet(STANDARD,0,&b)!=1||packet(PROVIDER,0,&c)!=1||io(63,0,&tail,1)!=0)return 1;
 return link_trio(&a,&b,&c);
}
