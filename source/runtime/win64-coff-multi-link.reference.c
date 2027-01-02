// SPDX-License-Identifier: MIT
/* Development reference for Cao native CMX1 -> CWP1 linker. */
typedef unsigned char B; typedef unsigned int U; typedef unsigned long long Q;
typedef long long I;
#define MS __attribute__((ms_abi))
#define API(a,r,...) (*(r (MS **)(__VA_ARGS__))(a))
#define CAO_WIN_FRAME_NO_ENTRY
#include "win64-coff-frame.reference.h"
#include "win64-coff-limits.reference.h"
#define COFF_SECTION_MAX 0xfeffu /* ordinary COFF: 0xff00..0xffff reserved */
#define ABSSEC (~0u)
#define DEBUGSEC (~1u)
#include "win64-coff-import-layout.reference.h"
#include "win64-coff-import-index.reference.h"
#define IAT_RVA 0x1120u
#define IMPORT_KIND 5u
#define IMPORT_DIRECT_KIND 6u
#define ADDRSIG_SECTION 7u
#define CWP6 0x36505743u
#include "win64-unwind.reference.h"
/* Exact immutable name slices: input snapshots live through linking;
 * section-record synthetic names occupy private stable row storage. */
typedef struct {const B*p;U n;} Name;
typedef struct {const B *raw,*rel; B*uw_idx; U len,nrel,align,off,kind,imageoff,comdat,selection,key,drop,parent,root,unwind,has_aux,visiting,ordinal;Name name;} Sec;
typedef struct {Name name; U section,value,cls,type,aux,alias,common_off,section_record; B synthetic[6];} Sym;
typedef struct {U start,end;} Span;
typedef struct {Sec *s; Span *spans; Sym *sym; U *index; U nsec,nsym,stamp,cap,nindex,seccap;} Obj;
typedef struct {Name symbol,dll; U used,thunk,data,ordinal;} Import;
typedef struct {const B *raw; U len,used;} ArchiveObj;
typedef struct {Obj scratch,*objs; U capacity; B *image; U count,size,entry,nimp,narch,nstatic,archcap,staticcap,impcap,nkeynames; ArchiveObj *statics; Import *archive,*imports; ImportKey*impkeys;} State;
/* Grow only as qualified object records are encountered, including
 * archive extraction. Old buffers live until process exit (geometric
 * total); no pointer into objs survives an insertion. */
static int reserve_object(State*m){
 if(m->count<m->capacity)return 1;
 if(m->count==~0u)return 0;
 U cap=m->capacity?m->capacity:4;
 if(cap<=m->count)cap=cap>~0u/2?m->count+1:cap*2;
 Q bytes=(Q)cap*sizeof(Obj);
 Obj *next=API(0x401098,Obj*,void*,Q,U,U)(0,bytes,0x3000,4);
 if(!next)return 0;
 for(U i=0;i<m->count;i++)next[i]=m->objs[i];
 m->objs=next;m->capacity=cap;return 1;
}
/* Archive index/long-name/meta records need no candidate storage.
 * Store only validated short imports and ordinary candidates, in arrival
 * order. The enclosing U32 packet and each checked 60-byte ar header
 * bound total record count; allocation failure leaves no partial output.
 * Geometric old buffers live until exit, as with the object vector. */
static int reserve_archive_static(State*m){
 if(m->nstatic<m->staticcap)return 1;
 if(m->nstatic==~0u)return 0;
 U cap=m->staticcap?m->staticcap:4;
 if(cap<=m->nstatic)cap=cap>~0u/2?m->nstatic+1:cap*2;
 ArchiveObj*next=API(0x401098,ArchiveObj*,void*,Q,U,U)(0,(Q)cap*sizeof(ArchiveObj),0x3000,4);
 if(!next)return 0;
 for(U i=0;i<m->nstatic;i++)next[i]=m->statics[i];
 m->statics=next;m->staticcap=cap;return 1;
}
static int reserve_archive_import(State*m){
 if(m->narch<m->archcap)return 1;
 if(m->narch==~0u)return 0;
 U cap=m->archcap?m->archcap:4;
 if(cap<=m->narch)cap=cap>~0u/2?m->narch+1:cap*2;
 Import*next=API(0x401098,Import*,void*,Q,U,U)(0,(Q)cap*sizeof(Import),0x3000,4);
 if(!next)return 0;
 for(U i=0;i<m->narch;i++)next[i]=m->archive[i];
 m->archive=next;m->archcap=cap;return 1;
}
static U u16(const B*p){return p[0]|((U)p[1]<<8);}
static U u32(const B*p){return u16(p)|(u16(p+2)<<16);}
static Q u64(const B*p){return u32(p)|((Q)u32(p+4)<<32);}
static void put(B*p,U x){for(U i=0;i<4;i++)p[i]=(B)(x>>(i*8));}
static int eq(const B*a,const B*b,U n){for(U i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int range(U p,U n,U len){return p<=len&&n<=len-p;}
static int ident(B c,U j){return c=='_'||(c>=65&&c<=90)||(c>=97&&c<=122)||(j&&c>=48&&c<=57);}
/* COFF names remain opaque, case-sensitive byte identifiers. The additional
 * punctuation permits decorated compiler names, not DLL import semantics. */
static int symchar(B c,U j){return ident(c,j)||c=='?'||c=='@'||c=='$'||c=='.';}
static int name_order_slice(Name a,Name b){
 U n=a.n<b.n?a.n:b.n;
 for(U i=0;i<n;i++)if(a.p[i]!=b.p[i])return a.p[i]<b.p[i]?-1:1;
 return a.n<b.n?-1:a.n>b.n;
}
static int name_exact(Name a,const B*p,U n){return a.n==n&&eq(a.p,p,n);}
static int name(Sym *s,const B*p,const B*str,U stlen){
 U max=8,j=0;int long_name=!u32(p);
 if(long_name){
  U off=u32(p+4);if(off<4||off>=stlen||(off>4&&str[off-1]))return 0;
  p=str+off;max=stlen-off;
 }
 for(;j<max&&p[j];j++)if(!symchar(p[j],j))return 0;
 if(long_name){if(j<9||j==max)return 0;}
 else{if(!j)return 0;for(U k=j;k<8;k++)if(p[k])return 0;}
 s->name=(Name){p,j};return 1;
}
static int same(const Sym*s,const Sym*t){return !name_order_slice(s->name,t->name);}
/* Object-local row IDs remain stable for relocations and auxiliary
 * references. The independent name index gives bounded O(n log n)
 * validation and logarithmic exact lookup. A scratch parser reuses its
 * allocation until ownership is transferred to a selected archive member. */
static int reserve_symbols(Obj*o,U n){
 if(n>o->cap){
  U cap=o->cap?o->cap:1;
  while(cap<n)cap=cap>~0u/2?n:cap*2;
  Q bytes=(Q)cap*(sizeof(Sym)+sizeof(U));
  Sym*next=API(0x401098,Sym*,void*,Q,U,U)(0,bytes,0x3000,4);
  if(!next)return 0;
  o->sym=next;o->index=(U*)(next+cap);o->cap=cap;
 }else for(U i=0;i<n;i++)o->sym[i]=(Sym){0};
 o->nindex=0;
 return 1;
}
/* Section counts are validated against their actual file header span.
 * Special symbol section numbers are not positive section IDs. Allocate according
 * to observed counts, with reusable geometric scratch for archive probes. */
static int reserve_sections(Obj*o,U n){
 if(n>o->seccap){
  U cap=o->seccap?o->seccap:1;
  while(cap<n)cap=cap>~0u/2?n:cap*2;
  Q bytes=(Q)cap*(sizeof(Sec)+2*sizeof(Span));
  Sec*next=API(0x401098,Sec*,void*,Q,U,U)(0,bytes,0x3000,4);
  if(!next)return 0;
  o->s=next;o->spans=(Span*)(next+cap);o->seccap=cap;
 }else for(U i=0;i<n;i++)o->s[i]=(Sec){0};
 return 1;
}
static void sift_spans(Span*p,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U c=root*2+1;
  if(c+1<n&&p[c].start<p[c+1].start)c++;
  if(p[root].start>=p[c].start)return;
  Span t=p[root];p[root]=p[c];p[c]=t;root=c;
 }
}
static void sort_spans(Span*p,U n){
 for(U i=n/2;i;i--)sift_spans(p,i-1,n);
 for(U i=n;i>1;){--i;Span t=p[0];p[0]=p[i];p[i]=t;sift_spans(p,0,i);}
}
static int span_interior(const Span*p,U n,U pos){
 U lo=0,hi=n;
 while(lo<hi){U mid=lo+(hi-lo)/2;if(p[mid].start<pos)lo=mid+1;else hi=mid;}
 return lo&&pos<p[lo-1].end;
}
static int name_order(const Sym*a,const Sym*b){
 return name_order_slice(a->name,b->name);
}
static int row_less(const Obj*o,U a,U b){
 int c=name_order(&o->sym[a],&o->sym[b]);return c<0||(!c&&a<b);
}
static void sift_rows(Obj*o,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U child=root*2+1;
  if(child+1<n&&row_less(o,o->index[child],o->index[child+1]))child++;
  if(!row_less(o,o->index[root],o->index[child]))return;
  U t=o->index[root];o->index[root]=o->index[child];o->index[child]=t;root=child;
 }
}
static int index_symbols(Obj*o){
 for(U i=0;i<o->nsym;i++)if(!o->sym[i].aux)o->index[o->nindex++]=i;
 U n=o->nindex;
 for(U i=n/2;i;i--)sift_rows(o,i-1,n);
 for(U i=n;i>1;){--i;U x=o->index[0];o->index[0]=o->index[i];o->index[i]=x;sift_rows(o,0,i);}
 // The former parser rejected a normal or weak row if any previous
 // primary row had the same name. Section auxiliary primaries were
 // exempt on insertion; stable row order preserves exactly that rule.
 for(U i=1;i<n;i++)if(!o->sym[o->index[i]].section_record&&
    same(&o->sym[o->index[i-1]],&o->sym[o->index[i]]))return 0;
 return 1;
}
static U symbol_lower_bound(const Obj*o,const Sym*s){
 U lo=0,hi=o->nindex;
 while(lo<hi){
  U mid=lo+(hi-lo)/2;
  if(name_order(&o->sym[o->index[mid]],s)<0)lo=mid+1;else hi=mid;
 }
 return lo;
}
static Sym* find_symbol(const Obj*o,const Sym*s){
 U lo=symbol_lower_bound(o,s);
 if(lo<o->nindex&&same(&o->sym[o->index[lo]],s))return &o->sym[o->index[lo]];
 return 0;
}

// Canonical COFF names: literal short section name or a decimal
// string-table offset in the section header. Symbol auxiliary names
// use the ordinary 0/offset encoding instead.
static int section_name(Name*out,const B*p,const B*str,U stlen,int symbol){
 U off=0,j=0;
 if(symbol&&!u32(p))off=u32(p+4);
 else if(!symbol&&p[0]=='/'){
  if(p[1]<'1'||p[1]>'9')return 0;
  for(j=1;j<8&&p[j];j++){
   if(p[j]<'0'||p[j]>'9'||off>(~0u-(p[j]-'0'))/10)return 0;
   off=off*10+p[j]-'0';
  }
  for(U k=j;k<8;k++)if(p[k])return 0;
 }
 if(off){
  if(off<4||off>=stlen||(off>4&&str[off-1]))return 0;
  for(j=0;j<stlen-off&&str[off+j];j++);
  if(j<9||j==stlen-off)return 0;
  *out=(Name){str+off,j};return 1;
 }
 for(j=0;j<8&&p[j];j++);
 for(U k=j;k<8;k++)if(p[k])return 0;
 if(!j)return 0;*out=(Name){p,j};return 1;
}
static int section_kind(Name name,U flag){
 const B*p=name.p;
 const B*base[4]={(const B*)".text",(const B*)".rdata",(const B*)".data",(const B*)".bss"};
 U sizes[4]={5,6,5,4};
 U flags[4]={0x60000020,0x40000040,0xc0000040,0xc0000080};
 for(U i=0;i<4;i++){
  U j=sizes[i];if(name.n<j||!eq(p,base[i],j)||(flag&0xff0fffffu)!=flags[i])continue;
  if(j==name.n)return i+1;
  if(p[j++]!='$'||j==name.n)return 0;
  for(;j<name.n;j++)if(!ident(p[j],1)&&p[j]!='.')return 0;
  return i+1;
 }
 return 0;
}
static int section_less(const Sec*a,const Sec*b){
 if(a->kind!=b->kind)return a->kind<b->kind;
 if(a->unwind!=b->unwind)return a->unwind<b->unwind;
 int c=name_order_slice(a->name,b->name);return c?c<0:a->ordinal<b->ordinal;
}
static void sift_sections(Sec**p,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U c=root*2+1;
  if(c+1<n&&section_less(p[c],p[c+1]))c++;
  if(!section_less(p[root],p[c]))return;
  Sec*t=p[root];p[root]=p[c];p[c]=t;root=c;
 }
}
static void sort_sections(Sec**p,U n){
 for(U i=n/2;i;i--)sift_sections(p,i-1,n);
 for(U i=n;i>1;){--i;Sec*t=p[0];p[0]=p[i];p[i]=t;sift_sections(p,0,i);}
}
static int parse(Obj *o,const B*p,U n){
 if(n<64)return 0;
 U big=(!u16(p)&&u16(p+2)==0xffff),head=big?56:20,row=big?20:18;
 U count,ns,so,stamp;
 if(big){
  /* MS BigObj version 2, distinct from version-zero short imports.
   * Reject unsupported anonymous object metadata/flags. */
  const B clsid[16]={0xc7,0xa1,0xba,0xd1,0xee,0xba,0xa9,0x4b,0xaf,0x20,0xfa,0xf6,0x6a,0xa4,0xdc,0xb8};
  if(u16(p+4)!=2||u16(p+6)!=0x8664||!eq(p+12,clsid,16)||u32(p+28)||u32(p+32)||u32(p+36)||u32(p+40))return 0;
  count=u32(p+44);so=u32(p+48);ns=u32(p+52);stamp=u32(p+8);
 }else{
  if(u16(p)!=0x8664||u32(p+16))return 0;
  count=u16(p+2);ns=u32(p+12);so=u32(p+8);stamp=u32(p+4);
 }
 if(!count||count>(big?0x7fffffffu:COFF_SECTION_MAX)||count>(n-head)/40)return 0;
 U at=head+40*count;
 if(!ns||so<at||!range(so,4,n)||ns>(n-so-4)/row)return 0;
 const B*str=p+so+ns*row;U stlen=u32(str);if(stlen<4||stlen!=n-(so+ns*row)||str[stlen-1])return 0;
 if(!reserve_sections(o,count)||!reserve_symbols(o,ns))return 0;
 o->nsec=count;o->nsym=ns;o->stamp=stamp;
 /* COFF permits data and relocation tables in either file order.
    Track every occupied span, then require disjoint, bounded ranges.
    Padding between occupied spans must be zero. */
 Span*spans=o->spans;U nranges=0,addrsig=0;
 for(U i=0;i<count;i++){
  const B*h=p+head+40*i;Sec*s=&o->s[i];U flag=u32(h+36),a=(flag>>20)&15;
  if(a>7||u32(h+8)||u32(h+12)||u32(h+28)||u16(h+34))return 0;
  s->comdat=(flag&0x1000)!=0;
  if(!section_name(&s->name,h,str,stlen,0))return 0;
  /* LLVM address-significance metadata is link-remove, alignment one.
     This linker does not perform identical-code/data folding. Keep the
     raw span in validation, never assign it a loadable image address. */
  if(name_exact(s->name,(const B*)".llvm_addrsig",13)){
   if(addrsig||flag!=0x00100800u||u16(h+32)||u32(h+24))return 0;
   addrsig=i+1;s->kind=ADDRSIG_SECTION;
  }else if(name_exact(s->name,(const B*)".xdata",6)||name_exact(s->name,(const B*)".pdata",6)){
   if((flag&~(0x1000u|COFF_RELOC_OVERFLOW))!=0x40300040u)return 0;
   s->kind=2;s->unwind=s->name.p[1]=='x'?1:2;
  }else if((s->kind=section_kind(s->name,flag&~(0x1000u|COFF_RELOC_OVERFLOW)))==0)return 0;
  s->align=a?1u<<(a-1):16;s->len=u32(h+16);s->nrel=u16(h+32);
  U raw=u32(h+20),rel=u32(h+24),skip,bytes;
  if(!coff_reloc_table(p,at,so,rel,s->nrel,flag,&s->nrel,&skip,&bytes))return 0;
  if(s->len>0x7fffffffu||(!s->len&&(s->nrel||s->comdat)))return 0;
  if(s->unwind&&(!s->len||(s->unwind==1?s->nrel:(s->len%12||s->nrel!=s->len/4))))return 0;
  if(s->kind==4){if(raw||s->nrel||rel)return 0;}
  else if(s->len){
   if(raw<at||!range(raw,s->len,so))return 0;
   s->raw=p+raw;spans[nranges++]=(Span){raw,raw+s->len};
   if(s->unwind==1&&!uw_xdata(s->raw,s->len))return 0;
  }else if(raw&&(raw<at||raw>so))return 0;
  /* Include the sentinel in overlap/padding validation, but never
   * expose it to symbol resolution or relocation application. */
  if(bytes){s->rel=p+rel+skip;spans[nranges++]=(Span){rel,rel+bytes};}
 }
 sort_spans(spans,nranges);
 for(U i=0;i<nranges;i++){
  if(spans[i].start<at)return 0;
  while(at<spans[i].start)if(p[at++])return 0;
  at=spans[i].end;
 }
 while(at<so)if(p[at++])return 0;
 /* Empty contributions are metadata only. A nonzero raw pointer must
    refer to a boundary, not bytes in another contribution. */
 for(U i=0;i<count;i++)if(!o->s[i].len){
  U raw=u32(p+head+40*i+20);
  if(span_interior(spans,nranges,raw))return 0;
 }
 for(U i=0;i<ns;i++){
  const B*r=p+so+i*row;Sym*s=&o->sym[i];s->value=u32(r+8);
  U sec=big?u32(r+12):u16(r+12);
  s->section=big?sec:sec==0xffff?ABSSEC:sec==0xfffe?DEBUGSEC:sec;
  s->type=u16(r+row-4);s->cls=r[row-2];
  /* IMAGE_SYM_CLASS_FILE, DEBUG section (-2): inert filename auxiliary
     rows. They are never definitions, imports or relocation targets. */
  if(s->cls==103){
   U aux=r[row-1];const B *f=r+row;
   if(!eq(r,(const B*)".file\0\0\0",8)||s->section!=DEBUGSEC||s->value||s->type||
      !aux||aux>4||i+aux>=ns||!f[0])return 0;
   U n=0;while(n<row*aux&&f[n])n++;
   for(U j=n;j<row*aux;j++)if(f[j])return 0;
   for(U j=0;j<=aux;j++)o->sym[i+j].aux=1;
   i+=aux;continue;
  }
  if((s->section>count&&s->section!=ABSSEC)|| (s->cls!=2&&s->cls!=3&&s->cls!=105)|| (s->type!=0&&s->type!=0x20))return 0;
  if(s->cls==105){
   // IMAGE_SYM_CLASS_WEAK_EXTERNAL, SEARCH_ALIAS only. A local
   // defined fallback is explicitly named by its primary row index.
   if(r[row-1]!=1||i+1>=ns||s->section||s->value||!name(s,r,str,stlen))return 0;
   const B*aux=r+row;s->alias=u32(aux);
   if(s->alias>=ns||u32(aux+4)!=3||u64(aux+8)||u16(aux+16)||(big&&u16(aux+18)))return 0;
   o->sym[++i].aux=1;continue;
  }
  if(r[row-1]){
   if(r[row-1]!=1||i+1>=ns||s->cls!=3||!s->section||s->section==ABSSEC||s->value||s->type)return 0;
   Sec *q=&o->s[s->section-1];const B*aux=r+row;
   Name sn={0};
   if(!section_name(&sn,r,str,stlen,1)||name_order_slice(sn,q->name)||q->has_aux||u32(aux)!=q->len||u16(aux+4)!=coff_aux_count(q->nrel)||u16(aux+6)||aux[15]||(!big&&u16(aux+16))||(big&&u16(aux+18)))return 0;
   q->selection=aux[14];
   if(q->comdat?(q->selection<1||q->selection>7):q->selection!=0)return 0;
   U num=u16(aux+12);if(big)num|=u16(aux+16)<<16;
   if(q->selection==5){if(!num||num>count||num==s->section)return 0;q->parent=num;}
   else if(num&&num!=s->section)return 0;
   q->has_aux=1;s->section_record=1;s->synthetic[0]='.';
   if(s->section<=16){s->synthetic[1]=(B)('0'+s->section);s->name=(Name){s->synthetic,2};}
   else if(s->section>0xffffu){ /* Full-width, disjoint from ordinary synthetic rows. */
    s->synthetic[1]='#';put(s->synthetic+2,s->section);s->name=(Name){s->synthetic,6};
   }else{ /* Internal only: outside the legal normal symbol alphabet. */
    U id=s->section;s->synthetic[1]='!';
    for(U k=0;k<4;k++){s->synthetic[2+k]=(B)('A'+(id&15));id>>=4;}
    s->name=(Name){s->synthetic,6};
   }
   if(q->kind==ADDRSIG_SECTION)s->aux=1;
   o->sym[++i].aux=1;continue;
  }
  if(!name(s,r,str,stlen))return 0;
  if(!s->section){if(s->cls!=2||(s->value&&(s->type||s->value>0x7fffffffu)))return 0;}
  else if(s->section==ABSSEC){if(s->type)return 0;}
  else if(o->s[s->section-1].unwind||o->s[s->section-1].kind==ADDRSIG_SECTION||s->value>=o->s[s->section-1].len||(s->type==0x20&&o->s[s->section-1].kind!=1))return 0;
 }
 if(!index_symbols(o))return 0;
 /* COFF addrsig is a sequence of canonical unsigned 32-bit LEB128
    symbol row indices. Reject overflow, redundant encodings, auxiliary
    rows, file records, metadata itself and out-of-range indices. */
 if(addrsig){
  if(!o->s[addrsig-1].has_aux)return 0;
  const Sec*q=&o->s[addrsig-1];
  for(U i=0;i<q->len;){
   U v=0,k=0,b;
   do{
    if(i==q->len||k==35)return 0;
    b=q->raw[i++];
    if(k==28&&(b&0xf0))return 0;
    v|=(b&127)<<k;k+=7;
   }while(b&128);
   if(k>7&&!b)return 0;
   if(v>=ns||o->sym[v].aux||o->sym[v].section==ABSSEC)return 0;
  }
  /* A section record is not a relocation or weak fallback target. */
 }
 for(U i=0;i<count;i++)if(o->s[i].unwind&&
    (!o->s[i].has_aux||(o->s[i].comdat&&o->s[i].selection!=5)))return 0;
 // Assign non-associative keys in a single symbol pass. Use a
 // one-based temporary key to distinguish an absent key from row zero.
 for(U i=0;i<count;i++){Sec*q=&o->s[i];if(q->comdat&&(!q->selection||!q->has_aux))return 0;}
 for(U j=0;j<ns;j++){
  Sym*t=&o->sym[j];if(t->aux||t->cls!=2||!t->section||t->section==ABSSEC)continue;
  Sec*q=&o->s[t->section-1];if(!q->comdat||q->selection==5)continue;
  if(t->value||q->key)return 0;q->key=j+1;
 }
 for(U i=0;i<count;i++){
  Sec*q=&o->s[i];if(!q->comdat)continue;
  if(q->selection!=5){if(!q->key)return 0;q->key--;continue;}
  if(q->root)continue;
  // Iterative graph validation, memoized roots, no fixed mask or stack.
  U at=i,root=0;
  while(o->s[at].selection==5){
   Sec*v=&o->s[at];
   if(v->root){root=v->root;break;}
   if(v->visiting)return 0;v->visiting=1;
   if(!v->parent||v->parent>count)return 0;at=v->parent-1;
  }
  if(!root){if(!o->s[at].comdat||!o->s[at].selection)return 0;root=at+1;}
  at=i;
  while(o->s[at].visiting){
   Sec*v=&o->s[at];v->root=root;v->visiting=0;at=v->parent-1;
  }
 }
 for(U i=0;i<ns;i++){Sym*s=&o->sym[i];if(s->cls!=105)continue;
  Sym*t=&o->sym[s->alias];
  if(t->aux||!t->section||t->section==ABSSEC||t->cls==105||!o->s[t->section-1].len||o->s[t->section-1].kind==ADDRSIG_SECTION||o->s[t->section-1].unwind||
     (s->type==0x20&&(t->type!=0x20||o->s[t->section-1].kind!=1)))return 0;
 }
 return 1;
}
// EXACT_MATCH compares raw contents and relocation meanings, not
// object-local symbol row indices. Global identifiers must agree;
// static references are supported only within their own contribution.
static int exact_target(const Obj*o,const Sec*q,U symbol){
 if(symbol>=o->nsym)return 0;
 const Sym*s=&o->sym[symbol];
 if(s->aux)return 0;
 if(s->cls==2)return 1;
 return s->cls==3&&s->section&&s->section!=ABSSEC && &o->s[s->section-1]==q;
}
static int exact_match(const Obj*o,const Sec*q,const Obj*p,const Sec*t){
 if(q->len!=t->len||q->nrel!=t->nrel)return 0;
 if(q->kind!=4&&!eq(q->raw,t->raw,q->len))return 0;
 for(U i=0;i<q->nrel;i++){
  const B*a=q->rel+10*i,*b=t->rel+10*i;
  U ai=u32(a+4),bi=u32(b+4);
  if(u32(a)!=u32(b)||u16(a+8)!=u16(b+8)||
     !exact_target(o,q,ai)||!exact_target(p,t,bi))return 0;
  const Sym*x=&o->sym[ai],*y=&p->sym[bi];
  if(x->cls!=y->cls||x->type!=y->type)return 0;
  if(x->cls==2){if(!same(x,y))return 0;}
  else if(x->value!=y->value)return 0;
 }
 return 1;
}
static int select_comdats(State*m){
 // Archive extraction can add a larger or newer candidate. Recompute
 // all selections from the retained object order, including associations.
 for(U i=0;i<m->count;i++)for(U j=0;j<m->objs[i].nsec;j++)m->objs[i].s[j].drop=!m->objs[i].s[j].len||m->objs[i].s[j].kind==ADDRSIG_SECTION;
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){
  Sec*q=&o->s[j];if(!q->comdat||q->selection==5)continue;Sym*key=&o->sym[q->key];
  if(q->selection==4)for(U k=0;k<q->nrel;k++)
   if(!exact_target(o,q,u32(q->rel+10*k+4)))return 0;
  for(U a=0;a<=i;a++){Obj*other=&m->objs[a];for(U b=0;b<(a==i?j:other->nsec);b++){
   Sec*t=&other->s[b];if(!t->comdat||t->selection==5||t->drop||!same(key,&other->sym[t->key]))continue;
   if(q->selection!=t->selection||q->selection==1||q->kind!=t->kind||
      name_order_slice(q->name,t->name)||key->type!=other->sym[t->key].type||
      q->align!=t->align)return 0;
   if(q->selection==3&&q->len!=t->len)return 0;
   if(q->selection==4&&!exact_match(o,q,other,t))return 0;
   // LARGEST can replace an earlier winner. The winner's own
   // associative descendants are evaluated after all selections.
   if((q->selection==6&&q->len>t->len)||(q->selection==7&&o->stamp>other->stamp))t->drop=1;
   else q->drop=1;
  }}
 }}
 // The exact parent contribution decides its descendants; no
 // per-section independent selection is allowed for association.
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){
  Sec*q=&o->s[j];if(q->selection==5)q->drop=o->s[q->root-1].drop;
 }}
 return 1;
}
/* Standard AMD64 short import objects: IMPORT_CODE/IMPORT_DATA, IMPORT_NAME or nonzero IMPORT_ORDINAL.
 * No export-as semantics. Data uses only a loaded IAT address. The import symbol is __imp_NAME.
 * Canonical names and case-insensitive DLL uniqueness avoid ambiguity. */
static int import_read(Import*q,const B*p,U n){
 if(n<24||u16(p)||u16(p+2)!=0xffff||u16(p+4)||u16(p+6)!=0x8664||
    u32(p+12)!=n-20)return 0;
 U flags=u16(p+18);
 if(flags!=4&&flags!=5&&flags!=0&&flags!=1)return 0;
 q->data=flags&1;
 if(flags<2){q->ordinal=u16(p+16);if(!q->ordinal)return 0;}
 /* Exact symbol bytes are retained in the immutable packet. Normalize
  * a DLL only if it contains uppercase bytes, with an actual-length copy. */
 U total=n-20,a=0;const B*sym=p+20;
 for(;a<total&&sym[a];a++)if(!ident(sym[a],a))return 0;
 if(!a||a>=total-1||(a>=6&&eq(sym,(const B*)"__imp_",6)))return 0;
 const B*d=sym+a+1;U b=total-a-2,upper=0;
 if(b<5||d[b])return 0;
 for(U i=0;i<b;i++){
  B c=d[i];if(!ident(c,i)&&c!='.'&&c!='-')return 0;
  if(c>='A'&&c<='Z')upper=1;
 }
 if(upper){
  B*lower=API(0x401098,B*,void*,Q,U,U)(0,b,0x3000,4);
  if(!lower)return 0;
  for(U i=0;i<b;i++){B c=d[i];lower[i]=(c>='A'&&c<='Z')?c+32:c;}
  d=lower;
 }
 if(!eq(d+b-4,(const B*)".dll",4))return 0;
 for(U j=0;j<b-4;j++)if(d[j]=='.')return 0;
 q->symbol=(Name){sym,a};q->dll=(Name){d,b};
 return 1;
}
static int import_add(State*m,const Import*q){
 if(m->nimp==m->impcap){
  if(m->nimp==~0u)return 0;
  U cap=m->impcap?m->impcap:4;
  if(cap<=m->nimp)cap=cap>~0u/2?m->nimp+1:cap*2;
  Import*next=API(0x401098,Import*,void*,Q,U,U)(0,(Q)cap*sizeof(Import),0x3000,4);
  if(!next)return 0;
  for(U i=0;i<m->nimp;i++)next[i]=m->imports[i];
  m->imports=next;m->impcap=cap;
 }
 m->imports[m->nimp++]=*q;return 1;
}
static int import_parse(State*m,const B*p,U n){Import q={0};return import_read(&q,p,n)&&import_add(m,&q);}
/* Validate the complete selected set in two distinct phases:
 * before ordinary archive extraction (explicit imports satisfy demand),
 * and after short-import selection (all selected keys must be unique).
 * The index points into immutable name fields in old geometric buffers;
 * indices remain valid while selected records are appended in input order. */
static int import_reindex(State*m){
 if(m->nimp==m->nkeynames)return 1;
 Q n=m->nimp;
 for(U i=0;i<m->nimp;i++)if(m->imports[i].ordinal)n++;
 if(n>~0u)return 0;
 ImportKey*k=API(0x401098,ImportKey*,void*,Q,U,U)(0,n*sizeof(*k),0x3000,4);
 if(!k)return 0;
 U at=0;
 for(U i=0;i<m->nimp;i++){
  Import*q=m->imports+i;k[at++]=(ImportKey){q->symbol.p,q->symbol.n,0,i};
  if(q->ordinal)k[at++]=(ImportKey){q->dll.p,q->dll.n,q->ordinal,i};
 }
 if(at!=n||!import_keys_unique(k,at))return 0;
 m->impkeys=k;m->nkeynames=m->nimp;return 1;
}
static int import_index(State*m,const Sym*s){
 if(s->name.n<6||!eq(s->name.p,(const B*)"__imp_",6))return -1;
 return import_key_find_slice(m->impkeys,m->nkeynames,s->name.p+6,s->name.n-6);
}
static int import_direct(State*m,const Sym*s){
 return import_key_find_slice(m->impkeys,m->nkeynames,s->name.p,s->name.n);
}
static int direct_slot(const Sec*q,U pos,U typ,I add,U last){
 if(add)return 0;
 if(typ==1)return 1; /* canonical MOV/initialized data checked by caller */
 return q->kind==1&&typ==4&&pos&&pos-1>=last&&(q->raw[pos-1]==0xe8||q->raw[pos-1]==0xe9);
}
static int import_slot(const Sec*q,U pos,U typ,I add,U last,U data){
 if(q->kind!=1||typ!=4||add||pos<2||pos-2<last)return 0;
 const B*p=q->raw+pos;
 if(p[-2]==0xff&&(p[-1]==0x15||p[-1]==0x25))return !data;
 return pos>=3&&pos-3>=last&&(p[-3]==0x48||p[-3]==0x4c)&&p[-2]==0x8b&&(p[-1]&0xc7)==5;
}
/* External section-zero symbols with nonzero value are tentative storage
 * definitions. Coalesce by name; the largest wins if no explicit writable
 * definition is present. Equal sizes retain the first object order. */
static int common(const Sym*s){return !s->aux&&s->cls==2&&!s->section&&s->value;}
static Sym *common_choice(State*m,const Sym*s){
 Sym*best=0;
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];
  Sym*t=find_symbol(o,s);
  if(!t||t->cls!=2)continue;
  if(t->section&&(t->section==ABSSEC||!o->s[t->section-1].drop))return 0;
  if(common(t)&&(!best||t->value>best->value))best=t;
 }
 return best;
}
static int lookup(State*m,const Sym*s,U *out,U *kind,U *begin,U *end){
 U found=0,strong_size=0;Sym*tentative=0;
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];
  Sym*t=find_symbol(o,s);
  if(!t||t->cls!=2)continue;
  if(common(t)){if(!tentative||t->value>tentative->value)tentative=t;continue;}
  if(!t->section)continue;
  if(t->section==ABSSEC){if(found++||s->type)return -1;*out=t->value;*kind=0;*begin=0;*end=~0u;continue;}
  Sec*q=&o->s[t->section-1];if(q->drop)continue;
  if(found++)return -1;
  if(s->type==0x20&&(q->kind!=1||t->type!=0x20))return -1;
  *out=q->off+t->value;*kind=q->kind;*begin=q->off;*end=q->off+q->len;
  strong_size=q->len-t->value;
 }
 if(tentative){
  if(s->type)return -1;
  if(found){if(*kind<3||strong_size<tentative->value)return -1;}
  else{
   *out=tentative->common_off;*kind=4;*begin=*out;*end=*out+tentative->value;
   return 1;
  }
 }
 return found==1;
}
static int resolve(State*m,Obj*o,const Sym*s,U *out,U *kind,U *begin,U *end){
 int i=import_index(m,s),j=import_direct(m,s);
 int r=lookup(m,s,out,kind,begin,end);
 if(i>=0){
  if(r||s->section||s->type||s->cls!=2)return 0;
  *out=IAT_RVA+16*(U)i;*kind=IMPORT_KIND;*begin=*out;*end=*out+8;return 1;
 }
 if(j>=0){
  if(r||s->section||s->type!=0x20||s->cls!=2||m->imports[j].data||!m->imports[j].thunk)return 0;
  *out=m->imports[j].thunk-1;*kind=IMPORT_DIRECT_KIND;*begin=*out;*end=*out+6;return 1;
 }
 if(r)return r==1;
 if(s->cls!=105||!o)return 0;
 // Do not guess which fallback wins if different objects declare
 // the same unresolved weak external. A strong definition wins first.
 for(U i=0;i<m->count;i++)if(&m->objs[i]!=o){
  Sym*w=find_symbol(&m->objs[i],s);if(w&&w->cls==105)return 0;
 }
 const Sym*t=&o->sym[s->alias];Sec*q=&o->s[t->section-1];
 if(q->drop)return t->cls==2&&lookup(m,t,out,kind,begin,end)==1;
 *out=q->off+t->value;*kind=q->kind;*begin=q->off;*end=q->off+q->len;
 return 1;
}
/* Import libraries contain short import records plus inert .idata descriptor
 * scaffolding. The PE writer creates its own descriptors; never link or
 * execute archive metadata. Validate the conventional LLVM/MS COFF shapes. */
static int archive_meta(const B*p,U n){
 if(n<64||u16(p)!=0x8664||u32(p+16))return 0;
 U sc=u16(p+2),ns=u32(p+12),so=u32(p+8),head=20+40*sc;
 if(!sc||sc>3||!ns||ns>32||!range(head,0,n)||so<head||!range(so,ns*18+4,n))return 0;
 const B*str=p+so+ns*18;U sl=u32(str);if(sl<4||sl!=n-(so+ns*18)||str[sl-1])return 0;
 U sections=0;
 for(U i=0;i<sc;i++){
  const B*h=p+20+40*i;U k=h[7]-'0',z=u32(h+16),r=u32(h+20),rel=u32(h+24),nr=u16(h+32);
  if(!eq(h,(const B*)".idata$",7)||k<2||k>6||(sections&(1u<<k))||
     u32(h+8)||u32(h+12)||u32(h+28)||u16(h+34)||
     (u32(h+36)&0xff0fffff)!=0xc0000040u||!z||r<head||!range(r,z,so))return 0;
  sections|=1u<<k;
  if(nr){if(rel<head||!range(rel,nr*10,so))return 0;
   for(U t=0;t<nr;t++){const B*q=p+rel+10*t;if(!range(u32(q),4,z)||u32(q+4)>=ns||u16(q+8)!=3)return 0;}
  }else if(rel)return 0;
 }
 U def=0;
 for(U i=0;i<ns;i++){
  const B*r=p+so+i*18;U sec=u16(r+12),aux=r[17];
  if(aux||sec>sc||u32(r+8)||u16(r+14)||(r[16]!=2&&r[16]!=3&&r[16]!=104))return 0;
  if(r[16]!=2||!sec)continue;
  if(++def!=1||u32(r))return 0;
  U off=u32(r+4),len=0;if(off<4||off>=sl)return 0;
  while(off+len<sl&&str[off+len])len++;
  if(off+len>=sl)return 0;
  const B*nm=str+off;
  if(sections==((1u<<2)|(1u<<6))){
   if(len<=20||!eq(nm,(const B*)"__IMPORT_DESCRIPTOR_",20))return 0;
  }else if(sections==(1u<<3)){
   if(len!=24||!eq(nm,(const B*)"__NULL_IMPORT_DESCRIPTOR",24))return 0;
  }else if(sections==((1u<<4)|(1u<<5))){
   if(len<=17||nm[0]!=127||!eq(nm+len-16,(const B*)"_NULL_THUNK_DATA",16))return 0;
  }else return 0;
 }
 return def==1;
}
static int ar_dec(const B*p,U n,U*out){
 U x=0;if(!n)return 0;
 for(U i=0;i<n;i++){if(p[i]<'0'||p[i]>'9'||x>(FRAME_MAX-(p[i]-'0'))/10)return 0;x=x*10+p[i]-'0';}
 *out=x;return 1;
}
static int archive_read(State*m,const B*p,U n){
 if(n<8||!eq(p,(const B*)"!<arch>\n",8))return 0;
 U at=8,table=0,ts=0,indexes=0,first_import=m->narch,first_static=m->nstatic;
 while(at<n){
  if(!range(at,60,n))return 0;
  const B*h=p+at;U nn=16,sz=10,z=0;
  while(nn&&h[nn-1]==' ')nn--;while(sz&&h[48+sz-1]==' ')sz--;
  if(!nn||h[58]!=96||h[59]!=10||!ar_dec(h+48,sz,&z))return 0;
  at+=60;if(!range(at,z,n))return 0;
  const B*q=p+at;at+=z;if(z&1){if(at==n||p[at++]!=10)return 0;}
  // Index payload is not authority; bounded records are scanned instead.
  if((nn==1&&h[0]=='/')||(nn==7&&eq(h,(const B*)"/SYM64/",7))){if(++indexes>2)return 0;continue;}
  if(nn==2&&eq(h,(const B*)"//",2)){if(table||!z)return 0;table=(U)(q-p);ts=z;continue;}
  if(h[0]=='/'){
   U off;if(!table||!ar_dec(h+1,nn-1,&off)||off>=ts||
      (off&&p[table+off-1]!=0&&p[table+off-1]!=10))return 0;
   U j=off;while(j<ts&&p[table+j]&&p[table+j]!=10)j++;
   if(j==off||j==ts)return 0;
  }else {
   // Standard short ar member names; members are never extracted by path.
   if(h[nn-1]=='/')nn--;if(!nn)return 0;
   for(U j=0;j<nn;j++)if(h[j]<33||h[j]>126||h[j]=='/'||h[j]=='\\')return 0;
  }
  if(z>=20&&!u16(q)&&u16(q+2)==0xffff&&!u16(q+4)){
   Import candidate={0};
   if(!import_read(&candidate,q,z)||!reserve_archive_import(m))return 0;
   m->archive[m->narch++]=candidate;
  }else if(!archive_meta(q,z)){
   // Validate all ordinary candidates, even when not eventually selected.
   if(!parse(&m->scratch,q,z)||!reserve_archive_static(m))return 0;
   m->statics[m->nstatic++]=(ArchiveObj){q,z,0};
  }
 }
 return at==n&&(first_import<m->narch||first_static<m->nstatic);
}
/* Select ordinary archive members in input order, to a fixed point.
 * Only unresolved strong externals pull a member; an explicit object or
 * explicit short import satisfies the demand first. COMDAT winners and
 * their associative groups are recalculated after every extraction. */
static int archive_static_select(State*m){
 for(;;){
  int changed=0;
  for(U i=0;i<m->nstatic;i++){
   ArchiveObj*a=&m->statics[i];if(a->used)continue;
   if(!parse(&m->scratch,a->raw,a->len))return 0;
   int demand=0;
   for(U j=0;j<m->count&&!demand;j++)for(U k=0;k<m->objs[j].nsym&&!demand;k++){
    Sym*s=&m->objs[j].sym[k];U x,y,z,w;
    if(s->aux||s->section||s->cls!=2)continue;
    int defined=lookup(m,s,&x,&y,&z,&w);if(defined<0)return 0;
    if(defined||import_index(m,s)>=0||import_direct(m,s)>=0)continue;
    Sym*t=find_symbol(&m->scratch,s);
    if(t&&t->cls==2&&(t->section||common(t)))demand=1;
   }
   if(!demand)continue;
   if(!reserve_object(m))return 0;
   m->objs[m->count++]=m->scratch;m->scratch=(Obj){0};a->used=1;changed=1;
   if(!select_comdats(m))return 0;
  }
  if(!changed)return 1;
 }
}
static int archive_select(State*m){
 /* Probe the two exact candidate spellings in the sorted object index
  * rather than re-scanning every symbol for each archive member. Inspect
  * equal-row ranges too: section-record primaries are permitted to share
  * names; only unresolved strong external rows can demand extraction.
  * Explicit pins are looked up using the pre-extraction index; newly
  * appended archive candidates must not mask duplicate demanded members. */
 for(U i=0;i<m->narch;i++){
  Import*q=&m->archive[i];int demand=0;
  Sym indirect={0},direct={0};const B*prefix=(const B*)"__imp_";B small[38],*prefixed=small;U len=q->symbol.n;
  if(len>31){prefixed=API(0x401098,B*,void*,Q,U,U)(0,6ull+len,0x3000,4);if(!prefixed)return 0;}
  for(U k=0;k<6;k++)prefixed[k]=prefix[k];
  frame_copy(prefixed+6,q->symbol.p,len);
  direct.name=q->symbol;indirect.name=(Name){prefixed,6+len};
  int pinned=import_key_find_slice(m->impkeys,m->nkeynames,q->symbol.p,len)>=0;
  for(U j=0;j<m->count;j++){
   Obj*o=m->objs+j;
   for(U form=0;form<2;form++){
    Sym*key=form?&indirect:&direct;
    for(U k=symbol_lower_bound(o,key);k<o->nindex;k++){
     Sym*s=o->sym+o->index[k];if(!same(s,key))break;
     if(s->aux||s->section||s->cls!=2)continue;
     U a,b,c,d;int defined=lookup(m,s,&a,&b,&c,&d);
     if(defined<0)return 0;
     if(!defined&&!pinned)demand=1;
    }
   }
  }
  if(demand&&!import_add(m,q))return 0;
 }
 return import_reindex(m);
}
static int unwind_rows(Obj*o,Sec*q,B*dest){
 for(U at=0;at<q->len;at+=12){
  Sec*targets[3];U vals[3];
  for(U k=0;k<3;k++){
   const B*r=q->rel+10*(at/4+k);U id=u32(r+4),v=u32(q->raw+at+4*k);
   if(u32(r)!=at+4*k||u16(r+8)!=3||id>=o->nsym)return 0;
   Sym*s=&o->sym[id];
   if(s->aux||s->cls!=3||!s->section||s->section==ABSSEC||s->value||s->type)return 0;
   Sec*t=&o->s[s->section-1];targets[k]=t;vals[k]=v;
   if(t->drop!=q->drop||v>t->len||(k!=1&&v==t->len)||
      (q->comdat?(k==2?t->root!=q->root:t!=&o->s[q->root-1]):t->comdat))return 0;
   if(k==2?(t->unwind!=1||(v&3)):t->kind!=1)return 0;
  }
  if(targets[0]!=targets[1]||vals[0]>=vals[1])return 0;
  Sec*x=targets[2];
  if(!x->uw_idx)x->uw_idx=uw_index(x->raw,x->len);
  if(!x->uw_idx||!uw_start(x->uw_idx,vals[2])||x->raw[vals[2]+1]>vals[1]-vals[0])return 0;
  if(!q->drop)for(U k=0;k<3;k++)put(dest+at+4*k,UW_RVA+targets[k]->off+vals[k]);
 }
 return 1;
}
/* Site collection follows object order, not final section order.
 * Heap-sort the actual claims to guarantee O(n log n) independent of
 * input order (no insertion shift over hundreds of thousands of sites). */
static void sift_sites(U*s,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U c=root*2+1;
  if(c+1<n&&s[c]<s[c+1])c++;
  if(s[root]>=s[c])return;
  U t=s[root];s[root]=s[c];s[c]=t;root=c;
 }
}
static void sort_sites(U*s,U n){
 for(U i=n/2;i;i--)sift_sites(s,i-1,n);
 for(U i=n;i>1;){--i;U t=s[0];s[0]=s[i];s[i]=t;sift_sites(s,0,i);}
}
/* The order of input .pdata records is independent of final code
 * order. Sort whole triples, retaining all paired code/xdata RVAs. */
static void swap_unwind(B*a,B*b){
 for(U j=0;j<12;j++){B t=a[j];a[j]=b[j];b[j]=t;}
}
static void sift_unwind(B*p,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U c=2*root+1;
  if(c+1<n&&u32(p+12*c)<u32(p+12*(c+1)))c++;
  if(u32(p+12*root)>=u32(p+12*c))return;
  swap_unwind(p+12*root,p+12*c);root=c;
 }
}
static void sort_unwind(B*p,U n){
 for(U i=n/2;i;i--)sift_unwind(p,i-1,n);
 for(U i=n;i>1;){--i;swap_unwind(p,p+12*i);sift_unwind(p,0,i);}
}
static int link(State*m,const B*p,U n){if(n<12||(u32(p)!=0x31584d43&&u32(p)!=0x32584d43))return 0;
 U aslr=u32(p)==0x32584d43,nsite=0;U*sites=0;Q sitecap=0;
 U total=u32(p+4);if(total<2||total>CAO_WIN64_PACKET_COUNT_MAX||total>(n-8)/24)return 0;
 U at=8;
 for(U i=0;i<total;i++){
  if(!range(at,4,n))return 0;U z=u32(p+at);at+=4;
  if(!range(at,z,n)||z<20)return 0;
  if(z>=8&&eq(p+at,(const B*)"!<arch>\n",8)){if(!archive_read(m,p+at,z))return 0;}
  else if(!u16(p+at)&&u16(p+at+2)==0xffff&&!u16(p+at+4)){if(!import_parse(m,p+at,z))return 0;}
  else {if(!reserve_object(m)||!parse(&m->objs[m->count],p+at,z))return 0;m->count++;}
  at+=z;
 }
 if(at!=n||!m->count||!import_reindex(m)||!select_comdats(m)||!archive_static_select(m)||m->count<2||!archive_select(m))return 0;
 // Stable global grouping by base kind then lexical full section name.
 // Equal names preserve object/section input order.
 U writable=0,nsort=0,unwind=0,code_end=0,xs=0,xn=0,ps=0;
 Q sections=0;
 for(U i=0;i<m->count;i++)sections+=m->objs[i].nsec;
 if(!sections||sections>~0u)return 0;
 Sec**ordered=API(0x401098,Sec**,void*,Q,U,U)(0,sections*sizeof(*ordered),0x3000,4);
 if(!ordered)return 0;
 for(U i=0;i<m->count;i++)for(U j=0;j<m->objs[i].nsec;j++){
  Sec*q=&m->objs[i].s[j];if(q->drop)continue;if(q->kind>=3)writable=1;if(q->unwind)unwind=1;
  q->ordinal=nsort;ordered[nsort++]=q;
 }
 sort_sections(ordered,nsort);
 for(U i=0;i<m->count;i++)for(U j=0;j<m->objs[i].nsym;j++){
  Sym*s=&m->objs[i].sym[j];if(common(s)&&common_choice(m,s)==s)writable=1;
 }
 if(unwind&&(aslr||m->nimp))return 0; /* fixed-address first profile */
 /* First plan the selected contributions, then allocate once. All
  * narrowing is preceded by a signed image bound; BSS and tentative
  * storage contribute virtual extent only. The exact ASLR directory
  * extent is finalized after relocation; unwind uses the actual rows. */
 U dynamic=0,variable=0,text=0x2000;ImportLayout il={0};Q records_bytes=0;
 if(m->nimp){
  Q strings=0,legacy=0;
  for(U i=0;i<m->nimp;i++){
   Import*q=&m->imports[i];U a=q->ordinal?0:q->symbol.n,b=q->dll.n;
   Q hn=q->ordinal?0:alignq((Q)a+3,2),dn=alignq((Q)b+1,2);
   strings+=hn+dn;legacy+=hn;
   if(a>31||b>31)variable=1;
   records_bytes+=alignq(12ull+a+b,4);
   U duplicate=0;
   if(m->nimp>3&&m->nimp<=6)for(U j=0;j<i;j++)if(!name_order_slice(q->dll,m->imports[j].dll))duplicate=1;
   if(!duplicate)legacy+=dn;
  }
  if(!variable)records_bytes=64ull*m->nimp;
  dynamic=variable||m->nimp>6||legacy>(m->nimp>3?0x80:0xb0);
  if(dynamic){if(!import_layout(m->nimp,strings,&il))return 0;text=il.text;}
 }
 U code_rva=text+128;
 U feature=aslr||m->nimp||unwind;
 U hdr=(writable||feature)?24:12,k=0;
 Q used=0;
 for(;k<nsort&&ordered[k]->kind<=2;k++){
  Sec*q=ordered[k];used=alignq(used,q->align);
  if(used+q->len>=0x80000000ull)return 0;
  q->off=q->imageoff=(U)used;
  if(q->kind==1)code_end=(U)(used+q->len);
  if(q->unwind==1){if(!xn)xs=(U)used;else if(used!=xs+xn)return 0;xn+=q->len;}
  if(q->unwind==2&&!ps)ps=(U)used;
  used+=q->len;
 }
 for(U i=0;i<m->count;i++)for(U j=0;j<m->objs[i].nsym;j++){
  Sym*s=&m->objs[i].sym[j];int k=import_direct(m,s);
  if(k<0||s->aux||s->section||s->cls!=2||s->type!=0x20||m->imports[k].data||m->imports[k].thunk)continue;
  used=alignq(used,16);
  if(used+6>=0x80000000ull)return 0;
  m->imports[k].thunk=(U)used+1;used+=6;
 }
 if(dynamic?!import_image_valid(&il,used,0,0,0):!pe_layout_valid(used,0,0))return 0;
 U rx=(U)used,rw=(U)(alignq(128+used,4096)-128);
 Q dl=0,mem=0;
 for(;k<nsort;k++){
  Sec*q=ordered[k];mem=alignq(mem,q->align);
  if((Q)rw+mem+q->len>=0x80000000ull)return 0;
  q->off=(U)(rw+mem);q->imageoff=(U)(used+mem);
  if(q->kind==3)dl=mem+q->len;
  mem+=q->len;
 }
 /* Tentative storage extends the zero-filled RW virtual extent only. */
 for(U i=0;i<m->count;i++)for(U j=0;j<m->objs[i].nsym;j++){
  Sym*s=&m->objs[i].sym[j];
  if(!common(s)||common_choice(m,s)!=s)continue;
  mem=alignq(mem,16);
  if((Q)rw+mem+s->value>=0x80000000ull)return 0;
  s->common_off=(U)(rw+mem);mem+=s->value;
 }
 if((writable&&!mem)||(dynamic?!import_image_valid(&il,rx,dl,mem,aslr?12:0):!pe_feature_layout_valid(rx,dl,mem,aslr?12:0,aslr||unwind)))return 0;
 if(unwind&&(!xn||ps!=xs+xn||!pe_unwind_layout_valid(rx,dl,mem,ps)))return 0;
 /* Count potentially live ADDR64 records from the actual selected
  * section tables. Scalar absolute rows do not consume claim slots;
  * other resolved scalar references can further reduce the final count. */
 if(aslr){
  for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){
   Sec*q=&o->s[j];if(q->drop||q->unwind)continue;
   for(U k=0;k<q->nrel;k++){const B*r=q->rel+10*k;U si=u32(r+4);
    if(u16(r+8)==1&&si<o->nsym&&o->sym[si].section!=ABSSEC)sitecap++;
   }
  }}
  if(!sitecap||sitecap>(~0u-98u)/4u)return 0;
  sites=API(0x401098,U*,void*,Q,U,U)(0,4*sitecap,0x3000,4);
  if(!sites)return 0;
 }
 Q tail=(aslr?4ull*sitecap:0)+(aslr&&m->nimp?8:variable?4:0)+records_bytes+(unwind?16:0);
 Q bytes=hdr+used+dl+tail;
 if(bytes>~0u)return 0;
 /* The direct PE writer moves payload in place; explicitly reserve
  * alignment and metadata tail room, not allocator page rounding. */
 m->image=frame_alloc((U)bytes);
 if(!m->image)return 0;
 for(U i=0;i<nsort;i++){
  Sec*q=ordered[i];if(q->kind!=4)frame_copy(m->image+hdr+q->imageoff,q->raw,q->len);
 }
 for(U i=0;i<m->nimp;i++)if(m->imports[i].thunk){
  U off=m->imports[i].thunk-1;B*d=m->image+hdr+off;d[0]=0xff;d[1]=0x25;
  put(d+2,IAT_RVA+16*i-(code_rva+off+6));
 }
 // Resolve every global row now (including unused ones), rejecting duplicates and missing names.
 U ent=0,kind=0,start=0,end=0;Sym entry={0};entry.name=(Name){(const B*)"cao_pfn",7};entry.type=0x20;
 if(!resolve(m,0,&entry,&ent,&kind,&start,&end)||kind!=1)return 0;
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsym;j++){Sym*s=&o->sym[j];U z,k;
  if(!s->aux&&(s->cls==2||s->cls==105)){
   // A definition exclusively in a discarded associative contribution
   // is dead unless a kept relocation actually refers to its name.
   if(s->section&&s->section!=ABSSEC){Sec*q=&o->s[s->section-1];if(q->selection==5&&q->drop)continue;}
   if(!resolve(m,o,s,&z,&k,&start,&end))return 0;
  }
 }}
 for(U i=0;i<m->count;i++){Obj*o=&m->objs[i];for(U j=0;j<o->nsec;j++){
  Sec*q=&o->s[j];U last=0;
  if(q->unwind){if(q->unwind==2&&!unwind_rows(o,q,q->drop?0:m->image+hdr+q->imageoff))return 0;continue;}
  for(U k=0;k<q->nrel;k++){const B*r=q->rel+10*k;U pos=u32(r),si=u32(r+4),typ=u16(r+8);
   U width=typ==1?8:typ==10?2:4;
   int relative=typ>=4&&typ<=9;
   if(typ<1||typ>11||si>=o->nsym||o->sym[si].aux||pos<last||
      !range(pos,relative?typ:width,q->len))return 0;
   /* In code only accept the canonical MOV r64,imm64 / MOV r32,imm32
      encodings, including high registers. Check preceding opcode bytes
      against the earlier relocation span, and prohibit all other modes. */
   if(!relative){
    if(q->kind==1){
     if(typ==1){if(pos<2||pos-2<last||(q->raw[pos-2]!=0x48&&q->raw[pos-2]!=0x49)||(q->raw[pos-1]&0xf8)!=0xb8)return 0;}
     else if(typ==2||typ==3){
      if(!pos||pos-1<last||(q->raw[pos-1]&0xf8)!=0xb8)return 0;
      if(pos>=2&&q->raw[pos-2]>=0x40&&q->raw[pos-2]<=0x4f){
       if(q->raw[pos-2]!=0x41||pos-2<last)return 0;
      }
     }else return 0;
    }else if((q->kind!=2&&q->kind!=3)||q->align<width||(pos&(width-1)))return 0;
   }
   Sym*s=&o->sym[si];U target,tgtkind,begin,limit;
   if(s->section&&s->section!=ABSSEC&&o->s[s->section-1].unwind)return 0;
   const B*raw=q->raw+pos;
   I add=typ==1?(I)u64(raw):typ==10?(I)u16(raw):(int)u32(raw);
   // Bound the addend before arithmetic, then require the target to remain in its section.
   I cap=0xffffffffLL;
   if(add< -cap||add>cap)return 0;
   if((typ==10||(typ<4&&s->type==0x20))&&add)return 0;
   // Even discarded contributions are structurally validated. They do
   // not materialize relocation targets or bytes in the output image.
   if(q->drop){
    if(s->section==ABSSEC){target=s->value;tgtkind=0;}
    else if(s->section){
     Sec*d=&o->s[s->section-1];I rel=(I)s->value+add;
     if(rel<0||rel>=d->len)return 0;
     last=pos+width;continue;
    }else if(!resolve(m,o,s,&target,&tgtkind,&begin,&limit))return 0;
    I rel=(I)target+add;
    if(tgtkind==IMPORT_KIND){if(!import_slot(q,pos,typ,add,last,m->imports[(target-IAT_RVA)/16].data))return 0;last=pos+4;continue;}
    if(tgtkind==IMPORT_DIRECT_KIND&&!direct_slot(q,pos,typ,add,last))return 0;
    if(!tgtkind){if((typ!=1&&typ!=2)||rel<0||(typ==2&&rel>0xffffffffLL))return 0;}
    else if(rel<begin||rel>=limit)return 0;
    last=pos+width;continue;
   }
   if(s->section==ABSSEC){target=s->value;tgtkind=0;}
   else if(s->section){
    Sec*d=&o->s[s->section-1];
    if(d->drop){if(s->cls!=2||lookup(m,s,&target,&tgtkind,&begin,&limit)!=1)return 0;}
    else{target=d->off+s->value;tgtkind=d->kind;begin=d->off;limit=d->off+d->len;}
   }else if(!resolve(m,o,s,&target,&tgtkind,&begin,&limit))return 0;
   B*dst=m->image+hdr+q->imageoff+pos;
   I t=(I)target+add;
   if(tgtkind==IMPORT_KIND){
    if(!import_slot(q,pos,typ,add,last,m->imports[(target-IAT_RVA)/16].data))return 0;
    I disp=(I)target-(code_rva+(I)q->off+pos+4);
    if(disp<(-2147483647LL-1)||disp>2147483647LL)return 0;
    put(dst,(U)disp);m->imports[(target-IAT_RVA)/16].used=1;last=pos+4;continue;
   }
   if(tgtkind==IMPORT_DIRECT_KIND){
    if(!direct_slot(q,pos,typ,add,last))return 0;
    int k=import_direct(m,s);if(k<0)return 0;
    m->imports[k].used=1;tgtkind=1;
   }
   if(!tgtkind){
    /* IMAGE_SYM_ABSOLUTE is a scalar value, never an image address.
       It may use absolute 32/64-bit relocations only. */
    if((typ!=1&&typ!=2)||(s->section&&s->section!=ABSSEC)||t<0||(typ==2&&t>0xffffffffLL))return 0;
    put(dst,(U)t);if(typ==1)put(dst+4,(U)((Q)t>>32));
    last=pos+width;continue;
   }
   if(t<begin||t>=limit)return 0;
   if(typ<4){
    if(aslr&&typ==2)return 0; /* no base-dependent 32-bit virtual addresses */
    if(aslr&&typ==1){
     if(nsite>=sitecap)return 0;
     sites[nsite++]=q->off+pos+code_rva;
    }
    Q value=(Q)t+code_rva+(typ==3?0:0x400000u);
    put(dst,(U)value);if(typ==1)put(dst+4,(U)(value>>32));
   }else if(typ==10){
    // Final PE section table: .idata=1, merged RX=2, optional RW=3.
    dst[0]=(B)(tgtkind<=2?2:3);dst[1]=0;
   }else if(typ==11){
    // Offset in final output section, not in the contribution or
    // image. RX includes the 128-byte provider-call prefix.
    I off=t+(tgtkind<=2?128:-(I)rw);
    if(off<0||off>0xffffffffLL)return 0;put(dst,(U)off);
   }else{
    I disp=t-((I)q->off+pos+typ);if(disp<(-2147483647LL-1)||disp>2147483647LL)return 0;
    put(dst,(U)disp);
   }
   last=pos+width;
  }
 }}
 if(unwind){
  B*payload=m->image+hdr;
  sort_unwind(payload+ps,(rx-ps)/12);
  if(!uw_table(payload,rx,code_end,xs,xn,ps))return 0;
 }
 if(aslr){
  sort_sites(sites,nsite);
  U relbytes=pe_dir64_size((const B*)sites,nsite);
  if(!relbytes||(dynamic?!import_image_valid(&il,rx,dl,mem,relbytes):!pe_feature_layout_valid(rx,dl,mem,relbytes,1)))return 0;
 }
 for(U i=0;i<m->nimp;i++)if(!m->imports[i].used)return 0;
 put(m->image,unwind?CWP6:m->nimp?(variable?(aslr?0x41505743:0x39505743):dynamic?(aslr?0x38505743:0x37505743):(aslr?0x35505743:0x34505743)):aslr?0x33505743:writable?0x32505743:0x31505743);put(m->image+4,ent);put(m->image+8,rx);
 if(writable||aslr||m->nimp||unwind){put(m->image+12,(U)dl);put(m->image+16,(U)mem);put(m->image+20,unwind?4:m->nimp?(U)(records_bytes/4+(aslr?2ull+nsite:variable?1:0)):nsite);}
 m->size=hdr+rx+(U)dl;
 if(unwind){put(m->image+m->size,code_end);put(m->image+m->size+4,xs);put(m->image+m->size+8,xn);put(m->image+m->size+12,ps);m->size+=16;}
 if(aslr&&m->nimp){put(m->image+m->size,nsite);put(m->image+m->size+4,m->nimp);m->size+=8;}
 else if(variable){put(m->image+m->size,m->nimp);m->size+=4;}
 for(U i=0;i<nsite;i++)put(m->image+m->size+4*i,sites[i]);
 m->size+=4*nsite;
 for(U i=0;i<m->nimp;i++){
  Import*q=&m->imports[i];
  B*d=m->image+m->size;U a=q->ordinal?0:q->symbol.n,b=q->dll.n;
  if(variable){
   put(d,a);put(d+4,b);put(d+8,q->ordinal);
   if(a)frame_copy(d+12,q->symbol.p,a);
   frame_copy(d+12+a,q->dll.p,b);
   m->size+=(U)alignq(12ull+a+b,4);
  }else{
   if(a)frame_copy(d,q->symbol.p,a);
   frame_copy(d+32,q->dll.p,b);
   if(q->ordinal){d[0]=0xff;d[1]=q->ordinal;d[2]=q->ordinal>>8;}
   m->size+=64;
  }
 }
 return 1;
}
#ifdef CAO_MULTI_LIBRARY
B *win_coff_read_stdin(Q fd,U *n){return frame_read(fd,FRAME_MAX,n);}
B *win_multi_parse(const B *p,U n){
 State*m=API(0x401098,State*,void*,Q,U,U)(0,sizeof(State),0x3000,4);if(!m)return 0;
 /* Caller owns the exact private input snapshot; linking is read-only. */
 return link(m,p,n)?m->image:0;
}
#else
__attribute__((used,noinline)) static int entry(void){
 Q in=API(0x401080,Q,int)(-10),out=API(0x401080,Q,int)(-11);
 State*m=API(0x401098,State*,void*,Q,U,U)(0,sizeof(State),0x3000,4);if(!m)return 1;
 U n=0;B *input=frame_read(in,FRAME_MAX,&n);
 if(!input||!link(m,input,n))return 1;
 U at=0;while(at<m->size){U got=0,want=m->size-at;if(want>65536)want=65536;if(!API(0x401090,int,Q,const void*,U,U*,void*)(out,m->image+at,want,&got,0)||!got||got>want)return 1;at+=got;}return 0;
}
__asm__(".section .text.entry,\"ax\"\n.globl _start\n_start:\nand $-16,%rsp\ncall entry\nsub $32,%rsp\nmov %eax,%ecx\ncall *0x4010a8\nud2\n");

#endif
