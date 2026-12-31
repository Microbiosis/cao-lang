// SPDX-License-Identifier: MIT
/* Native registry/workspace lock resolution. Development reference;
 * the distributed executable is reproduced from the corresponding Cao source. */
#define CAO_WIN_STDLIB
#ifdef CAO_WIN_RESOLVER_LIBRARY
#define check_cwb3 resolver_unused_check_cwb3
#endif
#define CAO_WIN_FRAME_NO_ENTRY
#include "win64-coff-lock.reference.c"
#include "linux-workspace-version.reference.h"
#include "win64-coff-limits.reference.h"
typedef unsigned short W;
#define MS __attribute__((ms_abi))
#define API(addr,ret,...) (*(ret (MS **)(__VA_ARGS__))(addr))
enum { ROW=65536, PATHCAP=4096, MAXC=128 };
typedef struct {char *name,*v,*path;struct parsed_version ver;} Candidate;
typedef struct {char raw[66];struct parsed_version ver;U mode;Q group,parent;} Req;
typedef struct {Candidate *c;char manifest[65],deps[65];Q group,cursor,req_base;int tried;} Pin;
typedef struct {char *name,*entry;char hash[65];int effect;} Use;
typedef struct {B *p;Q cap,n;} MetaBuf;
typedef struct {char *name;int kind,effect;} MetaEntry;
typedef struct {
 const W *root; Q nc,np,nr,na,reqcap,pincap,graphcap,linkcap;U nu,failures;int exhausted,budget,reviewed,aslr;
 Candidate *cs;Req *rs;Pin *ps;Use use[MAXC];const char **approved;Q *selected,*graph,*links;
 char workspace[ROW+1],digest[65];
 MetaBuf registry,manifest,deps,review,out;MetaEntry *entries;Q entrycap;
 Q *entry_index,indexcap,indexsize;
 B data[ROW+1],*objects;W path[PATHCAP];U objectn,objectcap;
 B *composed;Q composedn,compose_cap,compose_limit;
} State;
static int rank(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return (B)*a-(B)*b;}
static int eq(const char *a,const char *b){return a&&b&&!rank(a,b);}
static U len(const char *s){U n=0;while(s[n])n++;return n;}
static int eqn(const char *a,const char *b,U n){for(U i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static void copystr(char *d,const char *s){while((*d++=*s++));}
static int verb(const W *a,const char *b){while(*b&&*a==(B)*b){a++;b++;}return !*a&&!*b;}
static int ident(const char *s){
 if(!s||*s<'a'||*s>'z')return 0;
 for(U i=0;*s;i++,s++)if(i==64||!((*s>='a'&&*s<='z')||digit(*s)||*s=='-'))return 0;
 return 1;
}
static int hash64(const char *s){if(!s||len(s)!=64)return 0;for(U i=0;i<64;i++)if(!digit(s[i])&&!(s[i]>='a'&&s[i]<='f'))return 0;return 1;}
static int safe_part(const char *p,U n){
 if(!n||n>128||p[0]=='.'||p[n-1]=='.')return 0;
 U k=0;
 for(U i=0;i<n;i++){
  char c=p[i];if(!((c>='a'&&c<='z')||digit(c)||c=='-'||c=='_'||c=='.'))return 0;
  if(!k&&c=='.')k=i;
 }
 if(!k)k=n;
 if((k==3&&(eqn(p,"con",3)||eqn(p,"prn",3)||eqn(p,"aux",3)||eqn(p,"nul",3)))||
    (k==4&&(eqn(p,"com",3)||eqn(p,"lpt",3))&&digit(p[3])))return 0;
 return 1;
}
static int safe_path(const char *p){
 for(;;){const char *s=p;while(*p&&*p!='/'){if(p-s==128)return 0;p++;}if(!safe_part(s,p-s))return 0;if(!*p)return 1;p++;}
}
static int wide_base(State *s,const W *r,U *n){
 *n=0;while(r[*n]){if(*n==PATHCAP-1)return 0;s->path[*n]=r[*n];(*n)++;}
 s->path[*n]=0;return *n>0;
}
static int add_path(State *s,U *n,const char *p){
 if(*n&&s->path[*n-1]!='/'&&s->path[*n-1]!='\\'){if(*n==PATHCAP-1)return 0;s->path[(*n)++]='\\';}
 while(*p){if(*n==PATHCAP-1)return 0;s->path[(*n)++]=*p=='/'?'\\':(B)*p;p++;}
 s->path[*n]=0;return 1;
}
static U attr(const W *p){return API(0x4010d8,U,const W*)(p);}
static U last_error(void){return API(0x4010d0,U,void)();}
static int dir_attr(U a){return a!=~0u&&(a&0x10)&&!(a&0x400);}
static int dir_path(State *s,const char *base,U *n){
 if(!wide_base(s,s->root,n)||!dir_attr(attr(s->path)))return 0;
 if(!base)return 1;
 while(*base){
  char seg[129];U i=0;while(*base&&*base!='/'){if(i==128)return 0;seg[i++]=*base++;}seg[i]=0;
  if(!safe_part(seg,i)||!add_path(s,n,seg)||!dir_attr(attr(s->path)))return 0;
  if(*base)base++;
 }
 return 1;
}
/* Returns byte length, -1 for invalid/unreadable, -2 only for a truly missing
   optional leaf. Explicit root is local/trusted, named reparse points refused. */
static int read_file(const W *p,B *buf,U cap){
 U a=attr(p);if(a==~0u)return last_error()==2?-2:-1;
 if(a&(0x10|0x400|0x40))return -1;
 Q h=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(p,0x80000000u,1,0,3,0x00200080u,0);
 if(h==~0ull)return -1;
 U at=0,ok=0;
 while(at<=cap){
  U r=0,remain=cap+1-at;
  if(!API(0x401088,int,Q,void*,U,U*,void*)(h,buf+at,remain,&r,0)||r>remain)break;
  if(!r){ok=1;break;}at+=r;
 }
 return API(0x4010c0,int,Q)(h)&&ok?(int)at:-1;
}
static int pkg_path(State *s,const char *base,const char *dir,const char *file,const char *ext){
 U n=0;if(!dir_path(s,base,&n))return 0;
 if(dir&&(!add_path(s,&n,dir)||!dir_attr(attr(s->path))))return 0;
 if(!add_path(s,&n,file))return 0;
 if(ext){while(*ext){if(n==PATHCAP-1)return 0;s->path[n++]=(B)*ext++;}s->path[n]=0;}
 return 1;
}
static int pkg_file(State *s,const char *base,const char *dir,const char *file,const char *ext,B *buf,U cap){
 return pkg_path(s,base,dir,file,ext)?read_file(s->path,buf,cap):-1;
}
/* Reusable file snapshots: allocate on observed bytes, preserve exact EOF,
   and reuse the peak buffers across candidate backtracking. Allocations
   not reusable after growth are bounded by a geometric series. */
static void *meta_alloc(Q n){return API(0x401098,void*,void*,Q,U,U)(0,n,0x3000,4);}
static int meta_reserve(MetaBuf *b,Q need){
 if(need<=b->cap)return 1;
 Q cap=b->cap?b->cap:4096;
 while(cap<need){if(cap>(~0ull>>1)){cap=need;break;}cap*=2;}
 B *p=meta_alloc(cap);if(!p)return 0;
 for(Q i=0;i<b->n;i++)p[i]=b->p[i];
 b->p=p;b->cap=cap;return 1;
}
static int meta_read_path(const W *path,MetaBuf *b){
 b->n=0;
 U a=attr(path);if(a==~0u)return last_error()==2?-2:0;
 if(a&(0x10|0x400|0x40))return 0;
 Q h=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(path,0x80000000u,1,0,3,0x00200080u,0);
 if(h==~0ull)return 0;
 int ok=0;
 if(!meta_reserve(b,4096))goto end;
 for(;;){
  if(b->n==b->cap-1){
   B extra;U got=0;
   if(!API(0x401088,int,Q,void*,U,U*,void*)(h,&extra,1,&got,0)||got>1)break;
   if(!got){ok=1;break;}
   if(b->n>=(~0ull>>3)||!meta_reserve(b,b->n+2))break;
   b->p[b->n++]=extra;
  }
  Q free=b->cap-b->n-1;U want=free>65536?65536:(U)free,r=0;
  if(!want||!API(0x401088,int,Q,void*,U,U*,void*)(h,b->p+b->n,want,&r,0)||r>want)break;
  if(!r){ok=1;break;}
  if((Q)r>(~0ull>>3)-b->n)break;
  b->n+=r;
 }
 end:
 if(!API(0x4010c0,int,Q)(h)||!ok)return 0;
 b->p[b->n]=0;return 1;
}
static int meta_file(State *s,const char *base,const char *file,MetaBuf *b){
 return pkg_path(s,base,0,file,0)?meta_read_path(s->path,b):0;
}
/* Geometric vector storage with checked sizes; copy only active records.
   Superseded allocations sum to at most a geometric series. */
static void *vector_grow(void *old,Q *cap,Q used,Q need,Q unit){
 if(need<=*cap)return old;
 if(need>~0ull/unit)return 0;
 Q n=*cap?*cap:16;
 while(n<need){if(n>~0ull/unit/2){n=need;break;}n*=2;}
 B *p=meta_alloc(n*unit);if(!p)return 0;
 const B *q=old;for(Q i=0;i<used*unit;i++)p[i]=q[i];
 *cap=n;return p;
}
// SHA compression shared constants from the bounded CWB3 verifier, without
// using its u32 contiguous-length contract for arbitrary package payloads.
static void payload_block(U h[8],const B *p){
 U w[64];
 for(U i=0;i<16;i++){U v=0;for(U j=0;j<4;j++)v=(v<<8)|p[i*4+j];w[i]=v;}
 for(U i=16;i<64;i++){U x=w[i-15],y=w[i-2];w[i]=w[i-16]+(rr(x,7)^rr(x,18)^(x>>3))+w[i-7]+(rr(y,17)^rr(y,19)^(y>>10));}
 U a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
 for(U i=0;i<64;i++){
  U t=z+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+K[i]+w[i];
  U v=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));
  z=g;g=f;f=e;e=d+t;d=c;c=b;b=a;a=t+v;
 }
 h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;
}
/* Text metadata has no u32 wire length. Hash the same snapshot that will
   be parsed, using full SHA-256's 64-bit bit-length representation. */
static int meta_rows(MetaBuf *b,char hash[65],Q *lines){
 Q n=b->n;if(!n||n>(~0ull>>3)||b->p[n-1]!='\n')return 0;
 Q count=0;for(Q i=0;i<n;i++){
  B c=b->p[i];if((c<32&&c!='\t'&&c!='\n')||c>126)return 0;
  if(c=='\n')count++;
 }
 if(lines)*lines=count;
 if(!hash)return 1;
 U h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
 Q pos=0;for(;n-pos>=64;pos+=64)payload_block(h,b->p+pos);
 B tail[64];U rem=(U)(n-pos);
 for(U i=0;i<rem;i++)tail[i]=b->p[pos+i];tail[rem++]=0x80;
 for(U i=rem;i<64;i++)tail[i]=0;
 if(rem>56){payload_block(h,tail);for(U i=0;i<56;i++)tail[i]=0;}
 for(U i=0;i<8;i++)tail[63-i]=(B)((n*8)>>(i*8));
 payload_block(h,tail);
 const char *digits="0123456789abcdef";
 for(U i=0;i<64;i++)hash[i]=digits[(h[i/8]>>(28-4*(i%8)))&15];
 hash[64]=0;return 1;
}
static int collect(State *s,const B *p,U n){
 if(s->composedn>s->compose_limit||n>s->compose_limit-s->composedn)return 0;
 Q need=s->composedn+n;
 if(need>s->compose_cap){
  Q cap=s->compose_cap?s->compose_cap:(s->compose_limit<65536?s->compose_limit:65536);
  while(cap<need){if(cap>s->compose_limit-cap){cap=need;break;}cap*=2;}
  B *next=API(0x401098,B*,void*,Q,U,U)(0,cap,0x3000,4);
  if(!next)return 0;
  for(Q i=0;i<s->composedn;i++)next[i]=s->composed[i];
  // Resolver is a short-lived process; superseded allocations are reclaimed
  // on exit and their total size is bounded geometrically by the last size.
  s->composed=next;s->compose_cap=cap;
 }
 for(U i=0;i<n;i++)s->composed[s->composedn+i]=p[i];
 s->composedn=need;return 1;
}
static int payload_hash(State *s,const char *base,const char *dir,const char *file,const char *ext,const char *want,int append_data){
 if(!pkg_path(s,base,dir,file,ext))return 0;
 U attr0=attr(s->path);if(attr0==~0u||(attr0&(0x10|0x400|0x40)))return 0;
 Q fd=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(s->path,0x80000000u,1,0,3,0x00200080u,0);
 if(fd==~0ull)return 0;
 U h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
 Q total=0;U n=0;int ok=1;
 for(;;){
  n=0;
  while(n<65536){
   U r=0;
   if(!API(0x401088,int,Q,void*,U,U*,void*)(fd,s->data+n,65536-n,&r,0)||r>65536-n){ok=0;break;}
   if(!r)break;n+=r;
  }
  if(!ok||(Q)n>(~0ull>>3)-total||(append_data&&!collect(s,s->data,n))){ok=0;break;}
  total+=n;for(U i=0;i+64<=n;i+=64)payload_block(h,s->data+i);
  if(n<65536)break;
 }
 if(!API(0x4010c0,int,Q)(fd)||!ok)return 0;
 B tail[64];U rem=n%64;
 for(U i=0;i<rem;i++)tail[i]=s->data[n-rem+i];tail[rem++]=0x80;
 for(U i=rem;i<64;i++)tail[i]=0;
 if(rem>56){payload_block(h,tail);for(U i=0;i<56;i++)tail[i]=0;}
 for(U i=0;i<8;i++)tail[63-i]=(B)((total*8)>>(i*8));
 payload_block(h,tail);
 const B *digit=(const B*)"0123456789abcdef";
 for(U i=0;i<64;i++)if(want[i]!=digit[(h[i/8]>>(28-4*(i%8)))&15])return 0;
 return 1;
}
static int rows(char *p,int n,char *hash){
 if(n<=0||p[n-1]!='\n')return 0;
 for(int i=0;i<n;i++)if(((B)p[i]<32&&p[i]!='\t'&&p[i]!='\n')||(B)p[i]>126)return 0;
 if(hash){hexsha((B*)p,n,(B*)hash);hash[64]=0;}
 p[n]=0;return 1;
}
static char *row(char **p){
 char *s=*p;if(!*s)return 0;while(*s&&*s!='\n')s++;
 if(!*s)return 0;char *r=*p;*s=0;*p=s+1;return r;
}
static int columns(char *p,char **r,U n){
 if(!p)return 0;
 for(U i=0;i<n;i++){r[i]=p;while(*p&&*p!='\t')p++;if(p==r[i])return 0;
  if(i+1==n)return !*p;if(!*p)return 0;*p++=0;}
 return 0;
}
static int effects(char *s){
 if(eq(s,"pure"))return 0;int mask=0;
 for(;;){char *end=s;while(*end&&*end!=',')end++;int more=*end!=0;*end=0;
 int bit=eq(s,"read")?1:eq(s,"write")?2:eq(s,"spawn")?4:0;
 if(!bit||(mask&bit))return -1;mask|=bit;if(!more)return mask;s=end+1;}
}
static Q candidate_lower(State *s,const char *name);
static int require(State *s,const char *name,const char *v,Q parent){
 if(!ident(name))return 0;for(U i=0;v[i];i++)if(i==65)return 0;
 Q group=candidate_lower(s,name);
 if(group==s->nc||!eq(s->cs[group].name,name))return 0;
 if(s->nr==~0ull){s->exhausted=1;return 0;}
 Req *next=vector_grow(s->rs,&s->reqcap,s->nr,s->nr+1,sizeof(Req));
 if(!next){s->exhausted=1;return 0;}s->rs=next;
 Req *r=s->rs+s->nr;r->mode=*v=='^'?1:*v=='~'?2:0;
 if(!parse_version(v+(r->mode!=0),&r->ver)||(r->mode&&(r->ver.pre||r->ver.build)))return 0;
 copystr(r->raw,v);r->group=group;r->parent=parent;s->nr++;return 1;
}
/* Sort before any pin can refer to candidates. Two in-place heap passes
   check exact path and identity duplicates with bounded O(n log n) work;
   final order groups names and ranks versions in the original best order. */
static int compare(const struct parsed_version *a,const struct parsed_version *b);
static int candidate_order(const Candidate *a,const Candidate *b,int by_path){
 if(by_path)return rank(a->path,b->path);
 int k=rank(a->name,b->name);if(k)return k;
 k=compare(&a->ver,&b->ver);return k?-k:rank(a->v,b->v);
}
static void candidate_swap(Candidate *a,Candidate *b){Candidate t=*a;*a=*b;*b=t;}
static void candidate_sift(Candidate *v,Q n,Q i,int by_path){
 while(i<n/2){
  Q c=i*2+1;
  if(c+1<n&&candidate_order(v+c,v+c+1,by_path)<0)c++;
  if(candidate_order(v+i,v+c,by_path)>=0)break;
  candidate_swap(v+i,v+c);i=c;
 }
}
static void candidate_sort(Candidate *v,Q n,int by_path){
 for(Q i=n/2;i;i--)candidate_sift(v,n,i-1,by_path);
 for(Q i=n;i>1;i--){candidate_swap(v,v+i-1);candidate_sift(v,i-1,0,by_path);}
}
static int registry(State *s){
 Q lines=0;
 if(meta_file(s,0,"cao.registry",&s->registry)!=1||!meta_rows(&s->registry,0,&lines)||lines<2)return 0;
 Q count=lines-1;
 if(count>~0ull/sizeof(Candidate)||count>~0ull/sizeof(Q))return 0;
 s->cs=meta_alloc(count*sizeof(Candidate));s->selected=meta_alloc(count*sizeof(Q));if(!s->cs||!s->selected)return 0;
 char *p=(char*)s->registry.p,*r[4];if(!eq(row(&p),"CAO-REGISTRY\t1"))return 0;
 while(*p){
  if(s->nc==count||!columns(row(&p),r,4)||!eq(r[0],"package")||!ident(r[1])||!safe_path(r[3]))return 0;
  for(U k=0;r[2][k];k++)if(k==64)return 0;
  Candidate *c=s->cs+s->nc;if(!parse_version(r[2],&c->ver))return 0;
  c->name=r[1];c->v=r[2];c->path=r[3];s->nc++;
 }
 if(s->nc!=count)return 0;
 candidate_sort(s->cs,count,1);
 for(Q i=1;i<count;i++)if(eq(s->cs[i-1].path,s->cs[i].path))return 0;
 candidate_sort(s->cs,count,0);
 for(Q i=1;i<count;i++)if(eq(s->cs[i-1].name,s->cs[i].name)&&eq(s->cs[i-1].v,s->cs[i].v))return 0;
 return 1;
}
static Q candidate_lower(State *s,const char *name){
 Q a=0,b=s->nc;
 while(a<b){Q m=a+(b-a)/2;if(rank(s->cs[m].name,name)<0)a=m+1;else b=m;}
 return a;
}
static int workspace(State *s,const W *file){
 int n=read_file(file,(B*)s->workspace,ROW);if(!rows(s->workspace,n,s->digest))return 0;
 char *p=s->workspace,*r[4],*h=row(&p);s->budget=-1;
 if(eq(h,"CAO-WORKSPACE\t2")){
  if(!columns(row(&p),r,2)||!eq(r[0],"allow")||(s->budget=effects(r[1]))<0)return 0;
 }else if(!eq(h,"CAO-WORKSPACE\t1"))return 0;
 if(eqn(p,"image\t",6)){if(!eq(row(&p),"image\taslr"))return 0;s->aslr=1;}
 for(U nrow=0;*p;nrow++){
  if(nrow==MAXC)return 0;char *r0=row(&p);
  if(eqn(r0,"require\t",8)){if(!columns(r0,r,3)||!require(s,r[1],r[2],~0ull))return 0;}
  else{
   if(!columns(r0,r,4)||!eq(r[0],"use")||!ident(r[1])||!eq(r[2],"fragment")||!ident(r[3]))return 0;
   s->use[s->nu].name=r[1];s->use[s->nu++].entry=r[3];
  }
 }return s->nr&&s->nu;
}
static int kind(const char *p){return eq(p,"fragment")?0:eq(p,"tool")?1:eq(p,"example")?2:eq(p,"object")?3:eq(p,"object-source")?4:-1;}
/* Exact kind/name index, sharing the duplicate namespace for raw and
   source-emitted objects, but checking their actual kinds for effects. */
static int keykind(int k){return k>=3?3:k;}
static Q entry_hash(const char *name,int k){
 Q h=14695981039346656037ull^(U)keykind(k);
 while(*name){h^=(B)*name++;h*=1099511628211ull;}return h;
}
static int entry_prepare(State *s,Q count){
 if(!count||count>~0ull/sizeof(MetaEntry)||count>~0ull/2)return 0;
 if(count>s->entrycap){
  Q cap=s->entrycap?s->entrycap:16;
  while(cap<count){if(cap>~0ull/sizeof(MetaEntry)/2){cap=count;break;}cap*=2;}
  MetaEntry *p=meta_alloc(cap*sizeof(MetaEntry));if(!p)return 0;s->entries=p;s->entrycap=cap;
 }
 Q cap=16;
 while(cap<count*2){if(cap>~0ull/sizeof(Q)/2)return 0;cap*=2;}
 if(cap>s->indexcap){Q *p=meta_alloc(cap*sizeof(Q));if(!p)return 0;s->entry_index=p;s->indexcap=cap;}
 s->indexsize=cap;
 for(Q i=0;i<cap;i++)s->entry_index[i]=0;
 return 1;
}
static Q *entry_slot(State *s,const char *name,int k){
 Q i=entry_hash(name,k)&(s->indexsize-1);
 for(;;){
  Q *slot=s->entry_index+i;
  if(!*slot)return slot;
  MetaEntry *e=s->entries+(*slot-1);
  if(keykind(e->kind)==keykind(k)&&eq(e->name,name))return slot;
  i=(i+1)&(s->indexsize-1);
 }
}
static int load_pin(State *s,Pin *b,Q slot){
 Candidate *c=b->c;Q lines=0;
 if(meta_file(s,c->path,"cao.package",&s->manifest)!=1||!meta_rows(&s->manifest,b->manifest,&lines)||lines<=3||!entry_prepare(s,lines-3))return 0;
 char *p=(char*)s->manifest.p,*r[4];if(!eq(row(&p),"CAO-PACKAGE\t1")||!columns(row(&p),r,3)||!eq(r[0],"package")||
    !eq(r[1],c->name)||!eq(r[2],c->v)||!columns(row(&p),r,2)||!eq(r[0],"license")||!hash64(r[1])||!*p)return 0;
 if(!payload_hash(s,c->path,0,"LICENSE",0,r[1],0))return 0;
 const char *const dirs[]={"fragments","tools","examples","objects","objects"};
 Q count=0;
 for(U u=0;u<s->nu;u++)if(eq(s->use[u].name,c->name)){s->use[u].hash[0]=0;s->use[u].effect=-1;}
 while(*p){
  if(count>=lines-3||!columns(row(&p),r,4)||!eq(r[0],"file")||!ident(r[2])||!safe_part(r[2],len(r[2]))||!hash64(r[3]))return 0;
  int k=kind(r[1]);if(k<0)return 0;
  Q *index=entry_slot(s,r[2],k);if(*index)return 0;
  if(!payload_hash(s,c->path,dirs[k],r[2],k==3?".obj":".cao",r[3],0))return 0;
  s->entries[count]=(MetaEntry){r[2],k,-1};*index=++count;
  if(!k)for(U u=0;u<s->nu;u++)if(eq(s->use[u].name,c->name)&&eq(s->use[u].entry,r[2]))copystr(s->use[u].hash,r[3]);
 }
 if(count!=lines-3)return 0;
 for(U u=0;u<s->nu;u++)if(eq(s->use[u].name,c->name)&&!s->use[u].hash[0])return 0;
 int status=meta_file(s,c->path,"cao.deps",&s->deps);
 if(status==-2){copystr(b->deps,"-");goto policy;}
 if(status!=1||!meta_rows(&s->deps,b->deps,0))return 0;
 p=(char*)s->deps.p;char *h=row(&p);int v2=eq(h,"CAO-DEPS\t2");
 if(!v2&&!eq(h,"CAO-DEPS\t1"))return 0;
 while(*p){
  char *line=row(&p);
  if(v2&&eqn(line,"effect\t",7)){
   if(!columns(line,r,4))return 0;int k=kind(r[1]),mask=effects(r[3]);if(k<0||mask<0)return 0;
   Q *index=entry_slot(s,r[2],k);if(!*index)return 0;
   MetaEntry *e=s->entries+(*index-1);if(e->kind!=k||e->effect>=0)return 0;e->effect=mask;
   if(!k)for(U u=0;u<s->nu;u++)if(eq(s->use[u].name,c->name)&&eq(s->use[u].entry,r[2]))s->use[u].effect=mask;
  }else if(!columns(line,r,3)||!eq(r[0],"require")||!require(s,r[1],r[2],slot))return 0;
 }
policy:
 if(s->budget>=0)for(Q j=0;j<count;j++)if(s->entries[j].kind>=3&&(s->entries[j].effect<0||(s->entries[j].effect&~s->budget)))return 0;
 if(s->budget>=0)for(U u=0;u<s->nu;u++)if(eq(s->use[u].name,c->name)&&(s->use[u].effect<0||(s->use[u].effect&~s->budget)))return 0;
 return 1;
}
static Q pin(State *s,const char *name){
 Q g=candidate_lower(s,name);
 return g<s->nc&&eq(s->cs[g].name,name)?s->selected[g]:0;
}
static int compare(const struct parsed_version *a,const struct parsed_version *b){
 for(U i=0;i<3;i++)if(a->core[i]!=b->core[i])return a->core[i]<b->core[i]?-1:1;return 0;
}
static int matches(const Req *r,const Candidate *c){
 if(!r->mode)return eq(r->raw,c->v);
 if(c->ver.pre||compare(&c->ver,&r->ver)<0||c->ver.core[0]!=r->ver.core[0])return 0;
 if(r->mode==2||!r->ver.core[0]){
  if(c->ver.core[1]!=r->ver.core[1])return 0;
  if(r->mode==1&&!r->ver.core[1]&&c->ver.core[2]!=r->ver.core[2])return 0;
 }return 1;
}
/* Sparse graph: one edge per active requirement (parallel declarations
   count separately), then Kahn's nonrecursive topological traversal. */
static int complete(State *s){
 if(s->reviewed&&s->np!=s->na)return 0;
 for(U u=0;u<s->nu;u++)if(!pin(s,s->use[u].name))return 0;
 Q *g=vector_grow(s->graph,&s->graphcap,0,s->np,3*sizeof(Q));
 Q *links=vector_grow(s->links,&s->linkcap,0,s->nr,sizeof(Q));
 if(!g||!links){s->exhausted=1;return 0;}s->graph=g;s->links=links;
 Q *head=g,*degree=g+s->np,*queue=degree+s->np;
 for(Q i=0;i<s->np;i++){head[i]=~0ull;degree[i]=0;}
 for(Q i=0;i<s->nr;i++){
  Req *r=s->rs+i;if(r->parent==~0ull)continue;
  Q target=s->selected[r->group];if(!target||r->parent>=s->np)return 0;
  links[i]=head[r->parent];head[r->parent]=i;degree[target-1]++;
 }
 Q end=0;for(Q i=0;i<s->np;i++)if(!degree[i])queue[end++]=i;
 for(Q i=0;i<end;i++)for(Q e=head[queue[i]];e!=~0ull;e=links[e]){
  Q j=s->selected[s->rs[e].group]-1;if(!--degree[j])queue[end++]=j;
 }
 return end==s->np;
}
/* One frame per selected candidate, not one C stack frame per package.
   The anti-explosion budget counts failed search branches, not a
   successful graph's depth or number of packages. */
static int reject_branch(State *s){
 if(++s->failures>512)s->exhausted=1;
 return !s->exhausted;
}
static int solve(State *s){
 int enter=1;
 while(!s->exhausted){
  if(enter){
   Q need=s->nc;int valid=1;
   for(Q i=0;i<s->nr;i++){
    Req *r=s->rs+i;Q chosen=s->selected[r->group];
    if(chosen){if(!matches(r,s->ps[chosen-1].c)){valid=0;break;}}
    else if(r->group<need)need=r->group;
   }
   if(valid&&need==s->nc){if(complete(s))return 1;valid=0;}
   if(!valid){if(!reject_branch(s))return 0;goto backtrack;}
   if(s->np==~0ull)return 0;
   Pin *next=vector_grow(s->ps,&s->pincap,s->np,s->np+1,sizeof(Pin));
   if(!next)return 0;s->ps=next;
   next+=s->np;next->group=need;next->cursor=need;next->req_base=s->nr;next->tried=0;
   enter=0;
  }
  Pin *f=s->ps+s->np;
  Q group=f->group;
  const char *fixed=s->reviewed?s->approved[group]:0;
  if(s->reviewed&&!fixed){if(!reject_branch(s))return 0;goto backtrack;}
  while(!s->exhausted&&f->cursor<s->nc){
   Candidate *c=s->cs+f->cursor++;
   if(!eq(c->name,s->cs[group].name))break;
   if(fixed&&!eq(c->v,fixed))continue;
   int fits=1;for(Q i=0;i<s->nr;i++)if(s->rs[i].group==group&&!matches(s->rs+i,c)){fits=0;break;}
   if(!fits)continue;
   f->tried=1;Q slot=s->np++;f->c=c;s->selected[group]=slot+1;
   if(load_pin(s,f,slot)){enter=1;break;}
   s->np=slot;s->nr=f->req_base;s->selected[group]=0;
   if(!reject_branch(s))return 0;
  }
  if(enter)continue;
  if(!f->tried&&!reject_branch(s))return 0;
 backtrack:
  if(!s->np||s->exhausted)return 0;
  Pin *prev=s->ps+--s->np;s->nr=prev->req_base;s->selected[prev->group]=0;enter=0;
 }
 return 0;
}
static int record(State *s,const char **r,U n){
 for(U i=0;i<n;i++){
  U bytes=len(r[i]);Q need=s->out.n+bytes+1;
  if(need>0xffffffffull||!meta_reserve(&s->out,need))return 0;
  for(U j=0;j<bytes;j++)s->out.p[s->out.n++]=(B)r[i][j];
  s->out.p[s->out.n++]=i+1==n?'\n':'\t';
 }return 1;
}
static int make_lock(State *s){
 if(!record(s,(const char*[]){"CAO-DEPS-LOCK","1"},2)||!record(s,(const char*[]){"workspace",s->digest},2))return 0;
 /* Registry order is already lexical by name; only one selected slot
    exists at each group start. No additional quadratic pin sort. */
 for(Q i=0;i<s->nc;i++)if(s->selected[i]){
  Pin *p=s->ps+s->selected[i]-1;
  if(!record(s,(const char*[]){"package",p->c->name,p->c->v,p->manifest,p->deps},5))return 0;
 }
 for(U i=0;i<s->nu;i++){
  Use *u=s->use+i;Q j=pin(s,u->name);
  if(!j||!hash64(u->hash)||!record(s,(const char*[]){"use",u->name,s->ps[j-1].c->v,"fragment",u->entry,u->hash},6))return 0;
 }return 1;
}
static int review(State *s,const W *path){
 if(meta_read_path(path,&s->review)!=1||!meta_rows(&s->review,0,0)||s->review.n>0xffffffffull)return 0;
 s->approved=meta_alloc(s->nc*sizeof(char*));if(!s->approved)return 0;
 char *p=(char*)s->review.p,*r[5];
 if(!eq(row(&p),"CAO-DEPS-LOCK\t1")||!columns(row(&p),r,2)||!eq(r[0],"workspace")||!eq(r[1],s->digest))return 0;
 while(*p&&!eqn(p,"use\t",4)){
  if(!columns(row(&p),r,5)||!eq(r[0],"package")||!ident(r[1]))return 0;
  Q group=candidate_lower(s,r[1]);
  if(group==s->nc||!eq(s->cs[group].name,r[1])||s->approved[group])return 0;
  s->approved[group]=r[2];s->na++;
 }return s->na>0;
}
static int review_equal(State *s,const W *path){
 /* Approval strings remain in the parsed snapshot until solve completes;
    re-read exact bytes into a separate reusable buffer before publication. */
 return meta_read_path(path,&s->manifest)==1&&s->manifest.n==s->out.n&&
        eqn((char*)s->out.p,(char*)s->manifest.p,(U)s->out.n);
}
static int compose(State *s,Q limit){
 s->compose_limit=limit;
 for(U i=0;i<s->nu;i++){
  Use *u=s->use+i;Q j=pin(s,u->name);if(!j)return 0;
  if(!payload_hash(s,s->ps[j-1].c->path,"fragments",u->entry,".cao",u->hash,1))return 0;
 }return s->composedn>0;
}
static int publish(const W *path,const B *data,Q size){
 Q h=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(path,0x40000000u,0,0,1,0x80,0);
 if(h==~0ull)return 0;Q at=0;
 while(at<size){U n=0,want=(size-at>65536)?65536:(U)(size-at);if(!API(0x401090,int,Q,const void*,U,U*,void*)(h,data+at,want,&n,0)||!n||n>want)break;at+=n;}
 int ok=API(0x4010c0,int,Q)(h)&&at==size;
 if(!ok)API(0x4010c8,int,const W*)(path);return ok;
}
#ifdef CAO_WIN_RESOLVER_LIBRARY
/* Object entries are independently pinned by the selected package manifest.
   Re-read the exact manifest and verify the exact bytes copied into CMX1.
   Order is lexical package name, then lexical object entry, not registry order. */
static void object_u32(B *p,U n){for(U i=0;i<4;i++)p[i]=(B)(n>>(8*i));}
/* Canonical Cao byte-emitter subset, same byte semantics as native SDK
   rebuild. Never execute a package's arbitrary instructions. Source hash is
   checked before decoding; generated COFF bytes are pinned in CWB3. */
static int emit_coff(const B *src,U n,B *out,U cap,U *length){
 static const char *const op[]={"草·","草艹","曹·","操·","曹草","操草","·艹"};
 static const U lengths[]={5,6,5,5,6,6,5};
 static const int delta[]={1,-1,10,-10,16,-16};
 U pos=0,used=0,current=0,pending=0;
 while(pos<n){
  B c=src[pos];if(c==' '||c=='\r'||c=='\n'||c=='\t'){pos++;continue;}
  U k=0;while(k<7&&(lengths[k]>n-pos||!eqn((const char*)src+pos,op[k],lengths[k])))k++;
  if(k==7)return 0;
  pos+=lengths[k];pending=k!=6;
  if(pending)current=(current+delta[k])&255;
  else{if(used==cap)return 0;if(out)out[used]=(B)current;used++;}
 }
 if(pending)return 0;*length=used;return 1;
}
/* Exact file snapshot; re-check the hash over the bytes being copied.
 * The manifest was already validated during resolution. */
static B *object_snapshot(State*s,const char*base,const char*entry,const char*ext,const char*hash,U*n){
 if(!pkg_path(s,base,"objects",entry,ext))return 0;
 U a=attr(s->path);if(a==~0u||(a&(0x10|0x400|0x40)))return 0;
 Q fd=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(s->path,0x80000000u,1,0,3,0x00200080u,0);
 if(fd==~0ull)return 0;
 B *p=frame_read(fd,FRAME_MAX,n);
 if(!API(0x4010c0,int,Q)(fd)||!p)return 0;
 B h[64];hexsha(p,*n,h);return eqn((char*)h,hash,64)?p:0;
}
static int object_reserve(State*s,U used,U need){
 if(need<=s->objectcap)return 1;
 U cap=s->objectcap?s->objectcap:65536;
 while(cap<need){if(cap>FRAME_MAX-cap){cap=need;break;}cap*=2;}
 B *p=frame_alloc(cap);if(!p)return 0;
 if(s->objects)frame_copy(p,s->objects,used);
 s->objects=p;s->objectcap=cap;return 1;
}
static int compose_objects(State *s){
 U at=8,count=0;
 for(Q i=0;i<s->nc;i++)if(s->selected[i]){
  Pin *b=s->ps+s->selected[i]-1;
  char digest[65];if(meta_file(s,b->c->path,"cao.package",&s->manifest)!=1||!meta_rows(&s->manifest,digest,0)||!eq(digest,b->manifest))return 0;
  char *p=(char*)s->manifest.p,*r[4],*entry[CAO_WIN64_MAX_OBJECTS],*hash[CAO_WIN64_MAX_OBJECTS];B source[CAO_WIN64_MAX_OBJECTS];U k=0;
  if(!row(&p)||!row(&p)||!row(&p))return 0;
  while(*p){
   if(!columns(row(&p),r,4)||!eq(r[0],"file"))return 0;
   int generated=eq(r[1],"object-source");if(!generated&&!eq(r[1],"object"))continue;
   if(k>=CAO_WIN64_MAX_OBJECTS||count+k>=CAO_WIN64_MAX_OBJECTS||!ident(r[2])||!hash64(r[3]))return 0;
   entry[k]=r[2];source[k]=generated;hash[k++]=r[3];
  }
  for(U t=0;t<k;t++){
   int j=-1;for(U u=0;u<k;u++)if(entry[u]&&(j<0||rank(entry[u],entry[j])<0))j=u;
   U raw_n=0,obj_n=0;
   B *raw=object_snapshot(s,b->c->path,entry[j],source[j]?".cao":".obj",hash[j],&raw_n);
   if(!raw||at>FRAME_MAX-4)return 0;
   U cap=FRAME_MAX-at-4;
   if(source[j]){if(!emit_coff(raw,raw_n,0,cap,&obj_n))return 0;}
   else obj_n=raw_n;
   if(obj_n<20||obj_n>cap||!object_reserve(s,at,at+4+obj_n))return 0;
   B *out=s->objects+at+4;
   if(source[j]){U got;if(!emit_coff(raw,raw_n,out,obj_n,&got)||got!=obj_n)return 0;}
   else frame_copy(out,raw,obj_n);
   if(out[0]!=0x64||out[1]!=0x86){
    if(obj_n>=8&&eqn((const char*)out,"!<arch>\n",8)){}else{
    if(out[0]||out[1]||out[2]!=255||out[3]!=255||out[6]!=0x64||out[7]!=0x86)return 0;
    }
    /* Full short-import and archive validation is delegated to the locked native linker. */
   }
   object_u32(s->objects+at,obj_n);at+=4+obj_n;
   entry[j]=0;count++;
  }
 }
 if(count<2)return 0;
 object_u32(s->objects,s->aslr?0x32584d43:0x31584d43);object_u32(s->objects+4,count);s->objectn=at;
 return 1;
}
/* One process: resolve, check approved dependency lock, then compose. */
int resolver_prepare(const W *root,const W *ws,const W *approved,
                     const B **src,U *srcn,const B **lock,U *lockn,
                     const B **objects,U *objectn){
 State *s=API(0x401098,State*,void*,Q,U,U)(0,sizeof(State),0x3000,4);
 if(!s)return 0;
 s->root=root;s->reviewed=approved!=0;
 if(!registry(s)||!workspace(s,ws)||(approved&&!review(s,approved))||!solve(s)||!make_lock(s))return 0;
 if(approved){
  if(!review_equal(s,approved))return 0;
 }
 if((s->aslr&&!objects)||!compose(s,0xffffffffull)||(objects&&!compose_objects(s)))return 0;
 if(objects){*objects=s->objects;*objectn=s->objectn;}
 *src=s->composed;*srcn=(U)s->composedn;*lock=s->out.p;*lockn=(U)s->out.n;
 return 1;
}
#else
__attribute__((used,noinline)) static int main_entry(void){
 W *line=API(0x4010b0,W*,void)();int argc=0;
 W **a=API(0x401110,W**,W*,int*)(line,&argc);
 if(!a||(argc!=5&&argc!=6))return 1;
 int composing=argc==6&&verb(a[1],"--compose");
 int reviewed=composing||(argc==5&&verb(a[1],"--check"));
 if(!reviewed&&(argc!=5||!verb(a[1],"--resolve")))return 1;
 State *s=API(0x401098,State*,void*,Q,U,U)(0,sizeof(State),0x3000,4);
 if(!s)return 1;s->root=a[2];s->reviewed=reviewed;
 if(!registry(s)||!workspace(s,a[3])||(reviewed&&!review(s,a[4]))||!solve(s)||!make_lock(s))return 1;
 if(reviewed){
  if(!review_equal(s,a[4]))return 1;
  return composing?!(compose(s,~0ull)&&publish(a[5],s->composed,s->composedn)):0;
 }
 return !publish(a[4],s->out.p,s->out.n);
}

__asm__(".section .text.entry,\"ax\"\n.globl _start\n_start:\nand $-16,%rsp\ncall main_entry\nsub $32,%rsp\nmov %eax,%ecx\ncall *0x4010a8\nud2\n");

#endif
