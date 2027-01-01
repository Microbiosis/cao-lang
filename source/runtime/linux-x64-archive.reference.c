// SPDX-License-Identifier: MIT
// Development reference only; distributed tool is emitted by Cao source.
typedef unsigned long U;
static long sc(long n,long a,long b,long c) {
    long out; register long d asm("r10")=0;
    __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(d):"rcx","r11","memory");
    return out;
}
static U g(const unsigned char *p,U n) {
 U r=0;for(U i=0;i<n;i++)r|=(U)p[i]<<(8*i);return r;
}
static int write_all(long fd,const char *b,U n) {
 while(n){long r=sc(1,fd,(long)b,n);if(r==-4)continue;if(r<=0)return 1;b+=r;n-=r;}return 0;
}
// SPDX-License-Identifier: MIT
/* Native full archive selection. No invocation of ar, nm, or a host linker.
   Index records are not trusted as symbol authority: inspect every ET_REL
   symbol table for an explicit, unique definition. */
#include <sys/stat.h>
// Match the full SHA-256 bit-length representability boundary, not a fixed slot.
#define ARCHIVE_OBJECT_MAX ((1UL<<61)-1)
static unsigned char *ar_bytes;
static U ar_capacity;
static char ar_path[4096];
struct member { U off,len; };
static struct member *members;
static U member_count,member_capacity,ar_used,archive_count,archive_capacity,explicit_count;
static int defer_dynamic;
struct archive_id { U dev,ino; };
static struct archive_id *archive_ids;
static char symbol_name[256], output_name[4096];
static void *ar_map(U size){
 if(!size)return 0;
 register long r10 asm("r10")=0x22,r8 asm("r8")=-1,r9 asm("r9")=0;
 long p;asm volatile("syscall":"=a"(p):"a"(9L),"D"(0L),"S"(size),"d"(3L),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");
 return p<0?0:(void*)p;
}
static int ar_reserve(void **ptr,U *capacity,U need,U width){
 if(need<=*capacity)return 0;
 U max=0x7fffffffffffffffUL/width;
 if(need>max)return 1;
 U next=*capacity?*capacity:16;
 while(next<need){if(next>max/2){next=need;break;}next*=2;}
 U size=next*width;long p;
 if(*ptr){
  register long d asm("r10")=1,r8 asm("r8")=0;
  asm volatile("syscall":"=a"(p):"a"(25L),"D"((long)*ptr),"S"(*capacity*width),"d"(size),"r"(d),"r"(r8):"rcx","r11","memory");
  if(p<0)return 1;
 }else{
  p=(long)ar_map(size);if(!p)return 1;
 }
 *ptr=(void*)p;*capacity=next;return 0;
}
static int append_member(U off,U len){
 // member_for returns a signed int; -1 and -2 are not valid indices.
 if(member_count==0x7fffffffUL||ar_reserve((void**)&members,&member_capacity,member_count+1,sizeof *members))return 1;
 members[member_count++]=(struct member){off,len};return 0;
}
static int read_snapshot(long fd,U n){
 if(!n||n>0x7fffffffffffffffUL-ar_used||ar_reserve((void**)&ar_bytes,&ar_capacity,ar_used+n,1)){sc(3,fd,0,0);return 1;}
 U at=0;long k;unsigned char extra;
 while(at<n){k=sc(0,fd,(long)(ar_bytes+ar_used+at),n-at);if(k==-4)continue;if(k<=0){sc(3,fd,0,0);return 1;}at+=(U)k;}
 do{k=sc(0,fd,(long)&extra,1);}while(k==-4);
 int bad=sc(3,fd,0,0)!=0;return bad||k!=0;
}
static int ar_prefix(const char *s,const char *prefix){
 while(*prefix)if(*s++!=*prefix++)return 0;
 return 1;
}
static int ar_equal(const unsigned char *p,U n,const char *s){
 U i=0;while(i<n&&s[i]&&p[i]==(unsigned char)s[i])i++;
 return i==n&&!s[i];
}
static int ar_alnum(unsigned char x){
 return (x>='a'&&x<='z')||(x>='A'&&x<='Z')||(x>='0'&&x<='9');
}
static int ar_name(const unsigned char *p,U n,int symbol){
 if(!n||n>255||(!symbol&&(n<3||p[n-2]!='.'||p[n-1]!='o')))return 0;
 for(U i=0;i<n;i++)if(!ar_alnum(p[i])&&p[i]!='_'&&p[i]!='.'&&
    !(symbol?(p[i]=='@'||p[i]=='$'||p[i]=='?'):(p[i]=='+'||p[i]=='-')))return 0;
 return 1;
}
static int ar_decimal(const unsigned char *p,U n,U *v){
 if(!n)return 0;
 U x=0;
 for(U i=0;i<n;i++){
  if(p[i]<'0'||p[i]>'9'||x>(~0UL-(p[i]-'0'))/10)return 0;
  x=x*10+p[i]-'0';
 }
 *v=x;return 1;
}
static int ar_range(U off,U len,U bound){return off<=bound&&len<=bound-off;}
static int ar_elf(const unsigned char *p,U n){
 return n>=64&&n<=ARCHIVE_OBJECT_MAX&&g(p,8)==0x00010102464c457fUL&&
        g(p+16,4)==0x003e0001&&g(p+20,4)==1&&g(p+52,2)==64&&g(p+58,2)==64;
}
/* Return -1 for a malformed ELF, 0 for absent, 1 weak, 2 COMMON,
   3 strong definition.
   Reject ambiguous within-object exports rather than relying on symbol index. */
struct symtab { U at,len,str,tl,count,index; };
static int ar_symtab(const unsigned char *p,U n,struct symtab *v){
 if(!ar_elf(p,n))return -1;
 U sh=g(p+40,8),count=g(p+60,2),sym=0,str=0;
 if(!count||count>256||!ar_range(sh,count*64,n))return -1;
 for(U i=1;i<count;i++){
  const unsigned char *s=p+sh+i*64;
  if(g(s+4,4)==2){if(sym)return -1;sym=i;}
 }
 if(!sym)return -1;
 const unsigned char *s=p+sh+sym*64;
 U at=g(s+24,8),len=g(s+32,8),link=g(s+40,4);
 if(!link||link>=count||g(s+56,8)!=24||len<24||len%24||!ar_range(at,len,n))return -1;
 const unsigned char *tab=p+sh+link*64;
 U tl=g(tab+32,8);str=g(tab+24,8);
 if(g(tab+4,4)!=3||!tl||!ar_range(str,tl,n)||p[str]||p[str+tl-1])return -1;
 v->at=at;v->len=len;v->str=str;v->tl=tl;v->count=count;v->index=sym;
 return 0;
}
static int ar_export(const unsigned char *p,U n,const char *wanted){
 struct symtab v;
 if(ar_symtab(p,n,&v))return -1;
 int found=0;
 for(U i=24;i<v.len;i+=24){
  const unsigned char *x=p+v.at+i;U key=g(x,4),sec=g(x+6,2),bind=x[4]>>4;
  if(key>=v.tl)return -1;
  U k=key;while(k<v.tl&&p[v.str+k])k++;
  if(k==v.tl)return -1;
  if(sec&&(bind==1||bind==2)){
   if(sec>=v.count&&sec!=0xfff1&&sec!=0xfff2)return -1;
   if(ar_equal(p+v.str+key,k-key,wanted)){
    if(found)return -1;
    found=bind==2?1:sec==0xfff2?2:3;
   }
  }
 }
 return found;
}
/* Resolve the unique strongest definition, independent of archive ordering.
   Strong > COMMON > weak; a tie at the highest rank is ambiguous. */
static int member_for(const char *wanted){
 // Explicit object definitions satisfy demands before archive extraction.
 // Existing strong/COMMON/weak ranking still applies among archive members.
 int found=-1,rank=0,tie=0;
 for(U j=0;j<explicit_count;j++){
  int hit=ar_export(ar_bytes+members[j].off,members[j].len,wanted);
  if(hit<0)return -2;
  if(hit>rank){rank=hit;found=(int)j;}
  else if(hit==3&&rank==3)return -2;
 }
 if(found>=0)return found;
 for(U j=0;j<member_count;j++){
  int hit=ar_export(ar_bytes+members[j].off,members[j].len,wanted);
  if(hit<0)return -2;
  if(hit>rank){rank=hit;found=(int)j;tie=0;}
  else if(hit&&hit==rank)tie=1;
 }
 return tie?-2:found;
}
static unsigned ar_digits(char *dst,U value){
 char rev[20];unsigned n=0;
 do{rev[n++]=(char)('0'+value%10);value/=10;}while(value);
 for(unsigned i=0;i<n;i++)dst[i]=rev[n-1-i];
 dst[n]=0;return n;
}
static int output_path(const char *dir,int index){
 U n=0;while(dir[n]){if(n>=sizeof output_name-33)return 1;output_name[n]=dir[n];n++;}
 const char suffix[]="/archive-";
 for(U j=0;j<sizeof suffix-1;j++)output_name[n++]=suffix[j];
 n+=ar_digits(output_name+n,(U)index);
 output_name[n++]='.';output_name[n++]='o';output_name[n]=0;
 return 0;
}
static int write_member(const char *path,U off,U len){
 long fd=sc(2,(long)path,0x800c1,0600);if(fd<0)return 1;
 int fail=write_all(fd,(const char*)ar_bytes+off,len);
 if(sc(3,fd,0,0))fail=1;
 if(fail)sc(87,(long)path,0,0);
 return fail;
}
/* GNU as and GCC PIC commonly emit an undefined synthetic GOT marker
   with no relocation referring to that row. It is not an archive demand.
   Only skip the canonical unreferenced marker; a real relocation is not
   supported by this shortcut and we fail closed. */
static int unused_got_marker(const unsigned char *p,U n,const struct symtab *v,U index){
 U sh=g(p+40,8);
 for(U i=1;i<v->count;i++){
  const unsigned char *s=p+sh+i*64;U kind=g(s+4,4);
  if(kind!=4&&kind!=9)continue;
  U width=kind==4?24:16,off=g(s+24,8),len=g(s+32,8);
  if(g(s+40,4)!=v->index||!g(s+44,4)||g(s+44,4)>=v->count||
     g(s+56,8)!=width||len%width||!ar_range(off,len,n))return 0;
  for(U j=0;j<len;j+=width){
   U sym=g(p+off+j+12,4);
   if(sym>=v->len/24||sym==index)return 0;
  }
 }
 return 1;
}
/* Strong undefined symbols of each chosen member are resolved in symbol-table
   order. Already-selected definitions close cycles; weak undefineds do not
   pull members. All selections must fit the locked arity before any write. */
static int ar_closure(const char *wanted,const char *dir,int expected){
 int count=0;
 // Legacy short auto/mixed/dynamic protocols retain their eight-object
 // boundary. Both list protocols allocate for actual member count.
 int wide=expected==-2,automatic=expected<0;if(automatic)expected=wide?(int)member_count:8;
 if((U)expected>member_count){if(!automatic)return 1;expected=(int)member_count;}
 if(expected<2||explicit_count>(U)expected)return 1;
 int *chosen=ar_map((U)expected*sizeof *chosen);
 unsigned char *marked=ar_map(member_count);
 if(!chosen||!marked)return 1;
 int first=member_for(wanted);if(first<0)return 1;
 for(U j=0;j<explicit_count;j++){marked[j]=1;chosen[count++]=(int)j;}
 if((U)first>=explicit_count){if(count==expected)return 1;marked[first]=1;chosen[count++]=first;}
 for(int i=0;i<count;i++){
  const unsigned char *p=ar_bytes+members[chosen[i]].off;
  struct symtab v;if(ar_symtab(p,members[chosen[i]].len,&v))return 1;
  for(U k=24;k<v.len;k+=24){
   const unsigned char *x=p+v.at+k;
   if(g(x+6,2)||(x[4]>>4)!=1)continue;
   U key=g(x,4),end=key;
   if(key>=v.tl)return 1;
   while(end<v.tl&&p[v.str+end])end++;
   if(end==v.tl||!ar_name(p+v.str+key,end-key,1))return 1;
   if(ar_equal(p+v.str+key,end-key,"_GLOBAL_OFFSET_TABLE_")){
    if(x[4]!=0x10||x[5]||g(x+8,8)||g(x+16,8)||
       !unused_got_marker(p,members[chosen[i]].len,&v,k/24))return 1;
    continue;
   }
   for(U n=0;n<end-key;n++)symbol_name[n]=(char)p[v.str+key+n];
   symbol_name[end-key]=0;
   int found=member_for(symbol_name);
   /* Only absence is deferred; malformed or ambiguous archive exports fail.
      Final native DSO discovery and relocation must resolve the demand. */
   if(found==-1&&defer_dynamic)continue;
   if(found<0)return 1;
   if(!marked[found]){if(count==expected)return 1;marked[found]=1;chosen[count++]=found;}
  }
 }
 if(automatic?count<2:count!=expected)return 1;
 int written=0;
 for(;written<count;written++){
  struct member m=members[chosen[written]];
  if(output_path(dir,written)||write_member(output_name,m.off,m.len))break;
 }
 if(written==count){
  if(!automatic)return 0;
  char digits[21];unsigned len=ar_digits(digits,(U)count);if(!write_all(1,digits,len))return 0;
 }
 while(written){if(!output_path(dir,--written))sc(87,(long)output_name,0,0);}
 return 1;
}
/* Accept common BSD metadata records, including inline padded names. */
static int ar_bsd_index(const unsigned char *p,U n){
 return ar_equal(p,n,"__.SYMDEF")||ar_equal(p,n,"__.SYMDEF SORTED")||
        ar_equal(p,n,"__.SYMDEF_64")||ar_equal(p,n,"__.SYMDEF_64 SORTED");
}
/* Read each archive exactly once into a disjoint slice. Reject duplicate
   inode/device pairs, truncated/growing snapshots, and aggregate excess. */
static int ar_read(const char *path,const char *wanted,const char *out,int symbol,int expected){
 long fd=sc(2,(long)path,0xa0800,0);if(fd<0)return 1;
 struct stat st;
 if(sc(5,fd,(long)&st,0)<0||!S_ISREG(st.st_mode)||st.st_size<8){sc(3,fd,0,0);return 1;}
 for(U i=0;i<archive_count;i++)if(archive_ids[i].dev==(U)st.st_dev&&archive_ids[i].ino==(U)st.st_ino){sc(3,fd,0,0);return 1;}
 if(archive_count==~0UL||ar_reserve((void**)&archive_ids,&archive_capacity,archive_count+1,sizeof *archive_ids)){sc(3,fd,0,0);return 1;}
 archive_ids[archive_count++]=(struct archive_id){(U)st.st_dev,(U)st.st_ino};
 U n=(U)st.st_size;
 if(read_snapshot(fd,n))return 1;
 unsigned char *bytes=ar_bytes+ar_used;
 if(!ar_equal(bytes,8,"!<arch>\n"))return 1;
 U at=8,table=0,tablelen=0,selected=0,selected_len=0;
 int rank=0,tie=0;
 while(at<n){
  if(!ar_range(at,60,n))return 1;
  const unsigned char *h=bytes+at;U width=10,size=0,nn=16;
  while(width&&h[48+width-1]==' ')width--;
  while(nn&&h[nn-1]==' ')nn--;
  if(!nn||h[58]!=96||h[59]!=10||!ar_decimal(h+48,width,&size))return 1;
  at+=60;
  if(!ar_range(at,size,n))return 1;
  U obj=at,len=size;at+=size;
  if(size&1){if(at>=n||bytes[at++]!=10)return 1;}
  if(ar_equal(h,nn,"/")||ar_equal(h,nn,"/SYM64/")||ar_bsd_index(h,nn))continue;
  if(ar_equal(h,nn,"//")){
   if(table)return 1;
   table=obj;tablelen=size;continue;
  }
  const unsigned char *name=h;
  if(nn>3&&h[0]=='#'&&h[1]=='1'&&h[2]=='/'){
   U in=0;if(!ar_decimal(h+3,nn-3,&in)||!in||in>len)return 1;
   name=bytes+obj;nn=0;while(nn<in&&name[nn])nn++;
   for(U j=nn;j<in;j++)if(name[j])return 1;
   obj+=in;len-=in;if(ar_bsd_index(name,nn))continue;
  }else if(h[0]=='/'){
   U off=0;if(!table||!ar_decimal(h+1,nn-1,&off)||off>=tablelen||
      (off&&(off<2||bytes[table+off-2]!='/'||bytes[table+off-1]!=10)))return 1;
   name=bytes+table+off;nn=0;
   while(nn+1<tablelen-off&&(name[nn]!='/'||name[nn+1]!=10))nn++;
   if(nn+1>=tablelen-off)return 1;
  }else if(h[nn-1]=='/')nn--;
  if(!ar_name(name,nn,0)||!ar_elf(bytes+obj,len))return 1;
  if(expected){
   if(ar_export(bytes+obj,len,wanted)<0||append_member(ar_used+obj,len))return 1;
   continue;
  }
  int hit=symbol?ar_export(bytes+obj,len,wanted):ar_equal(name,nn,wanted);
  if(hit<0)return 1;
  if(hit>rank){rank=hit;selected=obj;selected_len=len;tie=0;}
  else if(hit&&hit==rank)tie=1;
 }
 if(at!=n)return 1;
 U base=ar_used;ar_used+=n;
 if(expected)return 0;
 return !selected||tie||write_member(out,base+selected,selected_len);
}
static int load_explicit(const char *path){
 if(*path!='/')return 1;
 long fd=sc(2,(long)path,0xa0800,0);if(fd<0)return 1;
 struct stat st;
 if(sc(5,fd,(long)&st,0)<0||!S_ISREG(st.st_mode)||st.st_size<64||
    (U)st.st_size>ARCHIVE_OBJECT_MAX){sc(3,fd,0,0);return 1;}
 U n=(U)st.st_size;
 if(read_snapshot(fd,n)||ar_export(ar_bytes+ar_used,n,"")<0||append_member(ar_used,n))return 1;
 ar_used+=n;explicit_count++;
 return 0;
}
static int ar_select(const char *spec,const char *out,int expected){
 int symbol=ar_prefix(spec,"ar-symbol:");
 const char *p=spec+(symbol?10:3),*last=0;
 for(const char *x=p;*x;x++)if(*x==':')last=x;
 if(!last||last==p||*p!='/'||(!expected&&(U)(last-p)>=sizeof ar_path))return 1;
 U wlen=0;const char *wanted=last+1;
 while(wanted[wlen])wlen++;
 if(!ar_name((const unsigned char*)wanted,wlen,symbol))return 1;
 // In recursive mode only, | separates explicit absolute archive paths.
 // No search path, implicit archive, or member-order preference is used.
 const char *start=p;
 for(const char *x=p;x<=last;x++){
  if(x!=last&&(!expected||*x!='|'))continue;
  U len=(U)(x-start);
  if(!len||*start!='/'||len>=sizeof ar_path)return 1;
  for(U i=0;i<len;i++)ar_path[i]=start[i];
  ar_path[len]=0;
  if(ar_read(ar_path,wanted,out,symbol,expected))return 1;
  if(x==last)break;
  start=x+1;
 }
 return expected?ar_closure(wanted,out,expected):0;
}

__attribute__((used)) void start(U *sp){
 const char *const *v=(const char *const *)(sp+1);
 int rc=1;
 if(*sp==3&&(ar_prefix(v[1],"ar:")||ar_prefix(v[1],"ar-symbol:"))&&v[2][0]=='/')
    rc=ar_select(v[1],v[2],0);
 if(*sp==5&&ar_prefix(v[1],"--closure")&&!v[1][9]&&ar_prefix(v[2],"ar-symbol:")&&v[4][0]=='/'){
    U n=0,arity=0;while(v[3][n]&&n<11)n++;
    if(n&&n<=10&&v[3][0]!='0'&&ar_decimal((const unsigned char*)v[3],n,&arity)&&arity>=2&&arity<=0x7fffffffU)
      rc=ar_select(v[2],v[4],(int)arity);
 }
 // Internal list protocol avoids a concatenated path argument. Count
 // identifies the first group; the remaining paths are distinct archives.
 if(*sp>=6&&v[3][0]=='/'&&
    ((ar_prefix(v[1],"--closure-static-list")&&!v[1][21])||
     (defer_dynamic=(ar_prefix(v[1],"--closure-dynamic-list")&&!v[1][22])))){
    U len=0,n=0,wlen=0;
    while(v[4][len]&&len<11)len++;
    while(v[2][wlen]&&wlen<256)wlen++;
    if(len&&len<=10&&(len==1||v[4][0]!='0')&&ar_decimal((const unsigned char*)v[4],len,&n)&&
       n<*sp-5&&ar_name((const unsigned char*)v[2],wlen,1)){
       int ok=1;for(U i=5;i<5+n;i++)if(load_explicit(v[i])){ok=0;break;}
       for(U i=5+n;ok&&i<*sp;i++)if(v[i][0]!='/'||ar_read(v[i],v[2],v[3],1,-1))ok=0;
       if(ok)rc=ar_closure(v[2],v[3],-2);
    }
 }
 if(*sp==4&&ar_prefix(v[1],"--closure-auto")&&!v[1][14]&&ar_prefix(v[2],"ar-symbol:")&&v[3][0]=='/')
    rc=ar_select(v[2],v[3],-1);
 if(*sp>=4&&*sp<=12&&ar_prefix(v[2],"ar-symbol:")&&v[3][0]=='/'&&
    ((ar_prefix(v[1],"--closure-mixed")&&!v[1][15]&&*sp>=5)||
     (defer_dynamic=(ar_prefix(v[1],"--closure-dynamic")&&!v[1][17])))){
    int ok=1;for(U i=4;i<*sp;i++)if(load_explicit(v[i])){ok=0;break;}
    if(ok)rc=ar_select(v[2],v[3],-1);
 }
 sc(60,rc,0,0);__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start\n ud2\n");
