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
enum { ARCHIVE_LIMIT=8*1024*1024, ARCHIVE_MEMBER_MAX=4096, ARCHIVE_OBJECT_MAX=65536 };
static unsigned char ar_bytes[ARCHIVE_LIMIT+1];
static char ar_path[4096];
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
  if(p[i]<'0'||p[i]>'9'||x>(ARCHIVE_LIMIT-(p[i]-'0'))/10)return 0;
  x=x*10+p[i]-'0';
 }
 *v=x;return 1;
}
static int ar_range(U off,U len,U bound){return off<=bound&&len<=bound-off;}
static int ar_elf(const unsigned char *p,U n){
 return n>=64&&n<=ARCHIVE_OBJECT_MAX&&g(p,8)==0x00010102464c457fUL&&
        g(p+16,4)==0x003e0001&&g(p+20,4)==1&&g(p+52,2)==64&&g(p+58,2)==64;
}
/* Return -1 for a malformed ELF, 0 for absent, 1 for one global/weak definition.
   Reject ambiguous within-object exports rather than relying on symbol index. */
static int ar_export(const unsigned char *p,U n,const char *wanted){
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
 int found=0;
 for(U i=24;i<len;i+=24){
  const unsigned char *x=p+at+i;U key=g(x,4),sec=g(x+6,2),bind=x[4]>>4;
  if(key>=tl)return -1;
  U k=key;while(k<tl&&p[str+k])k++;
  if(k==tl)return -1;
  if(sec&& (bind==1||bind==2)){
   if(sec>=count&&sec!=0xfff1&&sec!=0xfff2)return -1;
   if(ar_equal(p+str+key,k-key,wanted)){if(found)return -1;found=1;}
  }
 }
 return found;
}
/* Accept common BSD metadata records, including inline padded names. */
static int ar_bsd_index(const unsigned char *p,U n){
 return ar_equal(p,n,"__.SYMDEF")||ar_equal(p,n,"__.SYMDEF SORTED")||
        ar_equal(p,n,"__.SYMDEF_64")||ar_equal(p,n,"__.SYMDEF_64 SORTED");
}
static int ar_select(const char *spec,const char *out){
 int symbol=ar_prefix(spec,"ar-symbol:");
 const char *p=spec+(symbol?10:3),*last=0;
 U pathlen=0;
 for(const char *x=p;*x;x++){ if(*x==':')last=x; if(++pathlen>4096+256)return 1; }
 if(!last||last==p||*p!='/'||(U)(last-p)>=sizeof ar_path)return 1;
 U wlen=0;const char *wanted=last+1;
 while(wanted[wlen])wlen++;
 if(!ar_name((const unsigned char*)wanted,wlen,symbol))return 1;
 for(U i=0;i<(U)(last-p);i++)ar_path[i]=p[i];
 ar_path[last-p]=0;
 long fd=sc(2,(long)ar_path,0xa0800,0);if(fd<0)return 1; // no symlink, no blocking special file
 struct stat st;
 if(sc(5,fd,(long)&st,0)<0||!S_ISREG(st.st_mode)||st.st_size<8||st.st_size>ARCHIVE_LIMIT){sc(3,fd,0,0);return 1;}
 U n=0;long k;
 do{k=sc(0,fd,(long)(ar_bytes+n),sizeof ar_bytes-n);if(k>0)n+=(U)k;}while((k>0||k==-4)&&n<sizeof ar_bytes);
 if(sc(3,fd,0,0)||k!=0||n<8||n>ARCHIVE_LIMIT||!ar_equal(ar_bytes,8,"!<arch>\n"))return 1;
 U at=8,table=0,tablelen=0,selected=0,selected_len=0,count=0;
 while(at<n){
  if(++count>ARCHIVE_MEMBER_MAX||!ar_range(at,60,n))return 1;
  const unsigned char *h=ar_bytes+at;U width=10,size=0,nn=16;
  while(width&&h[48+width-1]==' ')width--;
  while(nn&&h[nn-1]==' ')nn--;
  if(!nn||h[58]!=96||h[59]!=10||!ar_decimal(h+48,width,&size))return 1;
  at+=60;
  if(!ar_range(at,size,n))return 1;
  U obj=at,len=size;at+=size;
  if(size&1){if(at>=n||ar_bytes[at++]!=10)return 1;}
  if(ar_equal(h,nn,"/")||ar_equal(h,nn,"/SYM64/")||ar_bsd_index(h,nn))continue;
  if(ar_equal(h,nn,"//")){
   if(table)return 1;
   table=obj;tablelen=size;continue;
  }
  const unsigned char *name=h;
  if(nn>3&&h[0]=='#'&&h[1]=='1'&&h[2]=='/'){
   U in=0;if(!ar_decimal(h+3,nn-3,&in)||!in||in>len)return 1;
   name=ar_bytes+obj;nn=0;while(nn<in&&name[nn])nn++;
   for(U j=nn;j<in;j++)if(name[j])return 1;
   obj+=in;len-=in;if(ar_bsd_index(name,nn))continue;
  }else if(h[0]=='/'){
   U off=0;if(!table||!ar_decimal(h+1,nn-1,&off)||off>=tablelen||
      (off&&(off<2||ar_bytes[table+off-2]!='/'||ar_bytes[table+off-1]!=10)))return 1;
   name=ar_bytes+table+off;nn=0;
   while(nn+1<tablelen-off&&(name[nn]!='/'||name[nn+1]!=10))nn++;
   if(nn+1>=tablelen-off)return 1;
  }else if(h[nn-1]=='/')nn--;
  if(!ar_name(name,nn,0)||!ar_elf(ar_bytes+obj,len))return 1;
  int hit=symbol?ar_export(ar_bytes+obj,len,wanted):ar_equal(name,nn,wanted);
  if(hit<0)return 1;
  if(hit){if(selected)return 1;selected=obj;selected_len=len;}
 }
 if(at!=n||!selected)return 1;
 fd=sc(2,(long)out,0x800c1,0600);if(fd<0)return 1;
 int fail=write_all(fd,(const char*)ar_bytes+selected,selected_len);
 if(sc(3,fd,0,0))fail=1;
 if(fail)sc(87,(long)out,0,0);
 return fail;
}

__attribute__((used)) void start(U *sp){
 const char *const *v=(const char *const *)(sp+1);
 int rc=1;
 if(*sp==3&&(ar_prefix(v[1],"ar:")||ar_prefix(v[1],"ar-symbol:"))&&v[2][0]=='/')
    rc=ar_select(v[1],v[2]);
 sc(60,rc,0,0);__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start\n ud2\n");
