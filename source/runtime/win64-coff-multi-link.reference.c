// SPDX-License-Identifier: MIT
/* Development reference for Cao native CMX1 -> CWP1 linker. */
typedef unsigned char B; typedef unsigned int U; typedef unsigned long long Q;
typedef long long I;
#define MS __attribute__((ms_abi))
#define API(a,r,...) (*(r (MS **)(__VA_ARGS__))(a))
#define LIM 1048576u
#define MAXOBJ 8
#define MAXSYM 256
#define MAXIMG 65536u
typedef struct {const B *raw,*rel; U len,nrel,align,off,kind,imageoff;} Sec;
typedef struct {B name[64]; U section,value,cls,type,aux,alias;} Sym;
typedef struct {Sec s[4]; Sym sym[MAXSYM]; U nsec,nsym;} Obj;
typedef struct {Obj objs[MAXOBJ]; B input[LIM+1], image[MAXIMG+24+1024]; U count,size,entry;} State;
static U u16(const B*p){return p[0]|((U)p[1]<<8);}
static U u32(const B*p){return u16(p)|(u16(p+2)<<16);}
static Q u64(const B*p){return u32(p)|((Q)u32(p+4)<<32);}
static void put(B*p,U x){for(U i=0;i<4;i++)p[i]=(B)(x>>(i*8));}
static int eq(const B*a,const B*b,U n){for(U i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int range(U p,U n,U len){return p<=len&&n<=len-p;}
static int ident(B c,U j){return c=='_'||(c>=65&&c<=90)||(c>=97&&c<=122)||(j&&c>=48&&c<=57);}
static int name(Sym *s,const B*p,const B*str,U stlen){
 if(!u32(p)){U off=u32(p+4);if(off<4||off>=stlen||(off>4&&str[off-1]))return 0;
  U j=0;for(;j<63&&off+j<stlen&&str[off+j];j++){if(!ident(str[off+j],j))return 0;s->name[j]=str[off+j];}
  return j>=9&&off+j<stlen&&!str[off+j];
 }
 U j=0;for(;j<8&&p[j];j++){if(!ident(p[j],j))return 0;s->name[j]=p[j];}
 for(U k=j;k<8;k++)if(p[k])return 0;
 return j>0;
}
static int same(const Sym*s,const Sym*t){return eq(s->name,t->name,64);}
static int parse(Obj *o,const B*p,U n){
 if(n<64||u16(p)!=0x8664||u32(p+16))return 0;
 U count=u16(p+2),ns=u32(p+12),so=u32(p+8),at=20+40*count;
 if(!count||count>4||!ns||ns>MAXSYM||!range(at,0,n)||!range(so,ns*18+4,n))return 0;
 o->nsec=count;o->nsym=ns;U kinds=0;
 for(U i=0;i<count;i++){
  const B*h=p+20+40*i;Sec*s=&o->s[i];U flag=u32(h+36),a=(flag>>20)&15;
  if(a>7||u32(h+8)||u32(h+12)||u32(h+28)||u16(h+34))return 0;
  if(eq(h,(const B*)".text\0\0\0",8)&&((flag&0xff0fffffu)==0x60000020))s->kind=1;
  else if(eq(h,(const B*)".rdata\0\0",8)&&((flag&0xff0fffffu)==0x40000040))s->kind=2;
  else if(eq(h,(const B*)".data\0\0\0",8)&&((flag&0xff0fffffu)==0xc0000040))s->kind=3;
  else if(eq(h,(const B*)".bss\0\0\0\0",8)&&((flag&0xff0fffffu)==0xc0000080))s->kind=4;
  else return 0;
  if(kinds&(1u<<s->kind))return 0;kinds|=1u<<s->kind;
  s->align=a?1u<<(a-1):16;s->len=u32(h+16);s->nrel=u16(h+32);
  if(!s->len||s->len>65534||s->nrel>256)return 0;
  if(s->kind==4){if(u32(h+20)||s->nrel||u32(h+24))return 0;}
  else {if(u32(h+20)!=at||!range(at,s->len,n))return 0;s->raw=p+at;at+=s->len;}
 }
 for(U i=0;i<count;i++){const B*h=p+20+40*i;Sec*s=&o->s[i];
  if(!s->nrel){if(u32(h+24))return 0;continue;}
  if(u32(h+24)!=at||!range(at,s->nrel*10,n))return 0;s->rel=p+at;at+=s->nrel*10;
 }
 if(at!=so)return 0;
 const B*str=p+so+ns*18;U stlen=u32(str);if(stlen<4||stlen>16384||stlen!=n-(so+ns*18)||str[stlen-1])return 0;
 U secaux=0;
 for(U i=0;i<ns;i++){
  const B*r=p+so+i*18;Sym*s=&o->sym[i];s->value=u32(r+8);s->section=u16(r+12);s->type=u16(r+14);s->cls=r[16];
  if(s->section>count|| (s->cls!=2&&s->cls!=3&&s->cls!=105)|| (s->type!=0&&s->type!=0x20))return 0;
  if(s->cls==105){
   // IMAGE_SYM_CLASS_WEAK_EXTERNAL, SEARCH_ALIAS only. A local
   // defined fallback is explicitly named by its primary row index.
   if(r[17]!=1||i+1>=ns||s->section||s->value||!name(s,r,str,stlen))return 0;
   const B*aux=r+18;s->alias=u32(aux);
   if(s->alias>=ns||u32(aux+4)!=3||u64(aux+8)||u16(aux+16))return 0;
   for(U j=0;j<i;j++)if(!o->sym[j].aux&&same(s,&o->sym[j]))return 0;
   o->sym[++i].aux=1;continue;
  }
  if(r[17]){
   if(r[17]!=1||i+1>=ns||s->cls!=3||!s->section||s->value||s->type)return 0;
   Sec *q=&o->s[s->section-1];const B*aux=r+18;
   const B*sn=(const B*)(q->kind==1?".text\0\0\0":q->kind==2?".rdata\0\0":q->kind==3?".data\0\0\0":".bss\0\0\0\0");
   if(!eq(r,sn,8)||(secaux&(1u<<s->section))||u32(aux)!=q->len||u16(aux+4)!=q->nrel||u16(aux+6)||(u16(aux+12)&&u16(aux+12)!=s->section)||u32(aux+14))return 0;
   secaux|=1u<<s->section;s->name[0]='.';s->name[1]=(B)('0'+s->section);
   o->sym[++i].aux=1;continue;
  }
  if(!name(s,r,str,stlen))return 0;
  if(!s->section){if(s->cls!=2||s->value)return 0;}
  else if(s->value>=o->s[s->section-1].len||(s->type==0x20&&o->s[s->section-1].kind!=1))return 0;
  for(U j=0;j<i;j++)if(!o->sym[j].aux&&same(s,&o->sym[j]))return 0;
 }
 for(U i=0;i<ns;i++){Sym*s=&o->sym[i];if(s->cls!=105)continue;
  Sym*t=&o->sym[s->alias];
  if(t->aux||!t->section||t->cls==105||
     (s->type==0x20&&(t->type!=0x20||o->s[t->section-1].kind!=1)))return 0;
 }
 return 1;
}
static int lookup(State*m,const Sym*s,U *out,U *kind,U *begin,U *end){
 U found=0;
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsym;j++){Sym*t=&o->sym[j];
  if(t->aux||t->cls!=2||!t->section||!same(t,s))continue;
  if(found++)return -1;
  Sec*q=&o->s[t->section-1];if(s->type==0x20&&(q->kind!=1||t->type!=0x20))return -1;
  *out=q->off+t->value;*kind=q->kind;*begin=q->off;*end=q->off+q->len;
 }}
 return found==1;
}
static int resolve(State*m,Obj*o,const Sym*s,U *out,U *kind,U *begin,U *end){
 int r=lookup(m,s,out,kind,begin,end);
 if(r)return r==1;
 if(s->cls!=105||!o)return 0;
 // Do not guess which fallback wins if different objects declare
 // the same unresolved weak external. A strong definition wins first.
 for(U i=0;i<m->count;i++)if(&m->objs[i]!=o)
  for(U j=0;j<m->objs[i].nsym;j++){
   Sym*w=&m->objs[i].sym[j];if(w->cls==105&&!w->aux&&same(w,s))return 0;
  }
 const Sym*t=&o->sym[s->alias];Sec*q=&o->s[t->section-1];
 *out=q->off+t->value;*kind=q->kind;*begin=q->off;*end=q->off+q->len;
 return 1;
}
static int link(State*m,U n){
 B*p=m->input;if(n<12||u32(p)!=0x31584d43)return 0;
 m->count=u32(p+4);if(m->count<2||m->count>MAXOBJ)return 0;
 U at=8;
 for(U i=0;i<m->count;i++){if(!range(at,4,n))return 0;U z=u32(p+at);at+=4;if(!range(at,z,n)||!parse(&m->objs[i],p+at,z))return 0;at+=z;}
 if(at!=n)return 0;
 U writable=0;
 for(U i=0;i<m->count;i++)for(U j=0;j<m->objs[i].nsec;j++)if(m->objs[i].s[j].kind>=3)writable=1;
 U hdr=writable?24:12,used=0;
 for(U kind=1;kind<=2;kind++)for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){Sec*q=&o->s[j];if(q->kind!=kind)continue;
  used=(used+q->align-1)&~(q->align-1);
  if(!range(used,q->len,MAXIMG))return 0;q->off=q->imageoff=used;
  for(U k=0;k<q->len;k++)m->image[hdr+used+k]=q->raw[k];used+=q->len;
 }}
 U rx=used,rw=((128+rx+4095)&~4095u)-128,dl=0,mem=0;
 for(U kind=3;kind<=4;kind++){
  for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){Sec*q=&o->s[j];if(q->kind!=kind)continue;
   mem=(mem+q->align-1)&~(q->align-1);
   if(!range(rx+mem,q->len,MAXIMG))return 0;
   q->off=rw+mem;q->imageoff=rx+mem;
   if(kind==3)for(U k=0;k<q->len;k++)m->image[hdr+rx+mem+k]=q->raw[k];
   mem+=q->len;
  }}if(kind==3)dl=mem;
 }
 if(!rx||(writable&&(!mem||dl>65534)))return 0;
 // Resolve every global row now (including unused ones), rejecting duplicates and missing names.
 U ent=0,kind=0,start=0,end=0;Sym entry={0};const B*en=(const B*)"cao_pfn";for(U i=0;i<7;i++)entry.name[i]=en[i];entry.type=0x20;
 if(!resolve(m,0,&entry,&ent,&kind,&start,&end)||kind!=1)return 0;
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsym;j++){Sym*s=&o->sym[j];U z,k;
  if(!s->aux&&(s->cls==2||s->cls==105)&&!resolve(m,o,s,&z,&k,&start,&end))return 0;
 }}
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){
  Sec*q=&o->s[j];U last=0;
  for(U k=0;k<q->nrel;k++){const B*r=q->rel+10*k;U pos=u32(r),si=u32(r+4),typ=u16(r+8);
   U width=typ==1?8:4;
   if(typ<1||typ>9||si>=o->nsym||o->sym[si].aux||pos<last||
      !range(pos,typ>=4?typ:width,q->len))return 0;
   /* Fixed-base COFF ADDR64, ADDR32, ADDR32NB in initialized data.
      No base-relocation table is emitted, so no ASLR claim. */
   if(typ<4&&((q->kind!=2&&q->kind!=3)||q->align<width||(pos&(width-1))))return 0;
   Sym*s=&o->sym[si];U target,tgtkind,begin,limit;
   if(s->section){Sec*d=&o->s[s->section-1];target=d->off+s->value;tgtkind=d->kind;begin=d->off;limit=d->off+d->len;}
   else if(!resolve(m,o,s,&target,&tgtkind,&begin,&limit))return 0;
   B*dst=m->image+hdr+q->imageoff+pos;
   I add=typ==1?(I)u64(dst):(int)u32(dst);
   // Bound the addend before arithmetic, then require the target to remain in its section.
   if(add<-(I)(2*MAXIMG)||add>2*MAXIMG)return 0;
   if(typ<4&&s->type==0x20&&add)return 0;
   I t=(I)target+add;if(t<begin||t>=limit)return 0;
   if(typ<4){
    Q value=(Q)t+0x2080u+(typ==3?0:0x400000u);
    put(dst,(U)value);if(typ==1)put(dst+4,(U)(value>>32));
   }else{
    I disp=t-((I)q->off+pos+typ);if(disp<(-2147483647LL-1)||disp>2147483647LL)return 0;
    put(dst,(U)disp);
   }
   last=pos+width;
  }
 }}
 put(m->image,writable?0x32505743:0x31505743);put(m->image+4,ent);put(m->image+8,rx);
 if(writable){put(m->image+12,dl);put(m->image+16,mem);put(m->image+20,0);}
 m->size=hdr+rx+dl;return 1;
}
#ifdef CAO_MULTI_LIBRARY
B *win_multi_parse(const B *p,U n){
 if(n>LIM)return 0;
 State*m=API(0x401098,State*,void*,Q,U,U)(0,sizeof(State),0x3000,4);if(!m)return 0;
 for(U i=0;i<n;i++)m->input[i]=p[i];
 return link(m,n)?m->image:0;
}
#else
__attribute__((used,noinline)) static int entry(void){
 Q in=API(0x401080,Q,int)(-10),out=API(0x401080,Q,int)(-11);
 State*m=API(0x401098,State*,void*,Q,U,U)(0,sizeof(State),0x3000,4);if(!m)return 1;
 U n=0;
 for(;;){U got=0;if(!API(0x401088,int,Q,void*,U,U*,void*)(in,m->input+n,LIM+1-n,&got,0)||got>LIM+1-n)return 1;
 if(!got)break;n+=got;if(n>LIM)return 1;}
 if(!link(m,n))return 1;
 U at=0;while(at<m->size){U got=0;if(!API(0x401090,int,Q,const void*,U,U*,void*)(out,m->image+at,m->size-at,&got,0)||!got||got>m->size-at)return 1;at+=got;}return 0;
}
__asm__(".section .text.entry,\"ax\"\n.globl _start\n_start:\nand $-16,%rsp\ncall entry\nsub $32,%rsp\nmov %eax,%ecx\ncall *0x4010a8\nud2\n");

#endif
