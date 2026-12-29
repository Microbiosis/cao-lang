// SPDX-License-Identifier: MIT
// Development reference. The distributed executable is emitted by Cao.
#include <sys/stat.h>
typedef unsigned long U;
typedef unsigned int W;
typedef unsigned short H;
typedef unsigned char B;
typedef struct {W type,flags; U off,va,pa,fs,ms,align;} P;
typedef struct { const char *lib,*sym,*ver; W d,so,vo; int data; } I;
static long call(long n,long a,long b,long c,long d,long e,long f){
 register long r10 __asm__("r10")=d,r8 __asm__("r8")=e,r9 __asm__("r9")=f;
 long ret; __asm__ volatile("syscall":"=a"(ret):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory"); return ret;
}
static const char interp[]="/lib64/ld-linux-x86-64.so.2";
static const B mark[]={15,11,67,65,79,45,68,89,78,45,73,77,80,79,82,84,45};
static const B data_mark[]="\017\013CAO-DYN-DATA---";
static void bytes(B*d,const B*s,U n){while(n--)*d++=*s++;}
static int match(const B*a,const B*b,U n){while(n--)if(*a++!=*b++)return 0;return 1;}
static int eq(const char*a,const char*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static int name(const char*s){
 U i=0;while(s[i]){unsigned c=(B)s[i];if(i>=63||!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||(i&&(c=='.'||c=='-'))))return 0;++i;}
 return (int)i;
}
static U page(U x){return (x+4095)&~4095UL;}
static void ph(P*p,W t,W f,U off,U va,U sz,U al){*p=(P){t,f,off,va,va,sz,sz,al};}
static W addstr(B*str,W*end,const char*s){
 W off=*end,len=(W)name(s);bytes(str+off,(const B*)s,len);*end=off+len+1;return off;
}
static W elfhash(const char*s){
 W h=0;while(*s){h=(h<<4)+(B)*s++;W g=h&0xf0000000;if(g)h^=g>>24;h&=~g;}return h;
}
static void tag(U*dyn,W*k,U t,U v){dyn[2*(*k)]=t;dyn[2*(*k)+1]=v;(*k)++;}
static int weak(int kind){return (kind>=3&&kind<=5)||kind==10;}
static W copy_width(int kind){return kind==8?4:kind==9?8:kind==11?1:kind==12?2:0;}
/* Match the prelinker's bounded direct RIP MOV/LEA claims independently.
 * Return the number of bytes before the displacement (0 rejects). */
static W copy_claim(const B *b,U f,W size){
 if(f<4098||(b[f-1]&0xc7)!=5)return 0;
 B op=b[f-2],prefix=f>=4099?b[f-3]:0,masked=prefix&0xfb;
 if(op==0x8d&&masked==0x48)return 3;
 if(size==1||size==2){
  if((size==1&&(op==0xb6||op==0xbe))||(size==2&&(op==0xb7||op==0xbf))){
   if(prefix!=0x0f)return 0;
   B rex=f>=4100?b[f-4]:0;
   if((rex&0xf3)==0x40)return 4;
   return ((rex&0xf0)==0x40||rex==0x66)?0:3;
  }
  if(size==1){
   if(op!=0x8a&&op!=0x88)return 0;
   if(masked==0x40)return 3;
   return ((prefix&0xf0)==0x40||prefix==0x66)?0:2;
  }
  if(op!=0x8b&&op!=0x89)return 0;
  if(prefix==0x66)return 3;
  return masked==0x40&&f>=4100&&b[f-4]==0x66?4:0;
 }
 if(masked==0x48)return size==8&&(op==0x8b||op==0x89)?3:0;
 if(size!=4||(op!=0x8b&&op!=0x89))return 0;
 if(masked==0x40)return f>=4100&&b[f-4]==0x66?0:3;
 if((prefix&0xf0)==0x40||prefix==0x66)return 0;
 return 2;
}
static int rel32(B*p,U target,U next){long delta=(long)target-(long)next;if(delta<(-2147483647L-1)||delta>2147483647L)return 1;*(W*)p=(W)delta;return 0;}
static int emit(const char*src,I*imp,W ni){
 const char*libs[8];W libcount=0,liboff[8],stri=1,versioned=0,tls=0;
 for(W i=0;i<ni;i++){
  if(!name(imp[i].lib)||!name(imp[i].sym)||(imp[i].ver&&!name(imp[i].ver)))return 1;
  W j=0;while(j<libcount&&!eq(libs[j],imp[i].lib))j++;
  if(j==libcount)libs[libcount++]=imp[i].lib;
  imp[i].d=j;
  versioned+=(imp[i].ver!=0);tls+=(imp[i].data==7);
 }
 long fd=call(2,(long)src,0xa0800,0,0,0,0);if(fd<0)return 1;
 struct stat st={0};if(call(5,fd,(long)&st,0,0,0,0)||!S_ISREG(st.st_mode)||st.st_size<4096)return 1;
 U size=(U)st.st_size;
 // Alignment + maximal 264 Rela records and one RW metadata page.
 const U extra=4096+3*4096+4096;
 if(size>0x00007fffffffffffUL-extra)return 1;
 U limit=size+extra;
 long p=call(9,0,limit,3,34,-1,0);if(p<0)return 1;
 B*b=(B*)p;U got=0;
 while(got<size){long n=call(0,fd,(long)(b+got),size-got,0,0,0);if(n==-4)continue;if(n<=0)return 1;got+=(U)n;}
 B end;long eof;do{eof=call(0,fd,(long)&end,1,0,0,0);}while(eof==-4);
 if(eof||call(3,fd,0,0,0,0,0))return 1;
 if(!match(b,(const B*)"\177ELF\002\001\001",7)||*(W*)(b+16)!=0x003e0002||*(U*)(b+32)!=64||*(U*)(b+40)||*(H*)(b+52)!=64||*(H*)(b+54)!=56)return 1;
 H count=*(H*)(b+56);if(count<2||count>5)return 1;
 P*tab=(P*)(b+64);U rx=0,maxva=0;
 for(U i=0;i<count;i++){
  P k=tab[i];if(k.type==0x6474e551){if(k.flags!=6)return 1;continue;}
  if(k.type!=1||k.flags<4||k.flags>6||k.align!=4096||k.off>size||k.fs>size-k.off||k.ms<k.fs||k.va<0x400000||k.va>0x00007fffffffffffUL-extra||k.ms>0x00007fffffffffffUL-extra-k.va||(k.va&4095)!=(k.off&4095))return 1;
  if(k.flags==5){if(i||k.va!=0x400000||k.off||k.fs<4096)return 1;rx=k.fs;}
  if(k.va+k.ms>maxva)maxva=k.va+k.ms;
 }
 if(!rx||*(U*)(b+24)<0x401000||*(U*)(b+24)>=0x400000+rx)return 1;
 for(U i=64+count*56;i<64+(count+5)*56;i++)if(b[i])return 1;
 U where[8];for(W i=0;i<8;i++)where[i]=0;
 for(U i=4096;i+18<=rx;i++){
  int object=match(b+i,data_mark,17);
  if(!object&&!match(b+i,mark,sizeof mark))continue;
  unsigned n=(unsigned)b[i+17]-'1';
  if(n>=ni||where[n]||object!=(imp[n].data>=2))return 1;
  U width=object?148:18;
  if(width>rx-i)return 1;
  where[n]=i;i+=width-1;
 }
 for(W i=0;i<ni;i++)if(!where[i])return 1;
 U claims[256],ends[256];W nc=0,absolute=0;
 for(W i=0;i<ni;i++)if(imp[i].data>=2){
  U at=where[i];W n=*(H*)(b+at+18);
  if((!n&&imp[i].data!=10)||n>32)return 1;
  for(W j=0;j<32;j++){
   W encoded=*(W*)(b+at+20+4*j);long off=(int)encoded;
   if(j>=n){if(off)return 1;continue;}
   U begin,end;
   if((encoded&0xc0000000U)==0x40000000U){
    // Tagged address cells are initialized RW, naturally aligned,
    // original zero placeholders (now carrying an addend), and must
    // fit an actual loadable file extent.
    W copy=copy_width(imp[i].data);
    if(!copy&&imp[i].data!=2&&imp[i].data!=6&&imp[i].data!=3&&imp[i].data!=4&&imp[i].data!=10)return 1;
    U f=at+(encoded&0x3fffffffU);int found=0;
    if(f<=at||(f&7)||f>size||size-f<8)return 1;
    U a=*(U*)(b+f);if(a>0x7fffffffUL||(copy?a>=copy:(a&&imp[i].data!=2)))return 1;
    for(U k=0;k<count;k++){
     P seg=tab[k];
     if(seg.type==1&&seg.flags==6&&f>=seg.off&&f-seg.off<=seg.fs&&seg.fs-(f-seg.off)>=8&&seg.va==0x400000+seg.off)found++;
    }
    if(found!=1)return 1;
    begin=f;end=f+8;if(!copy)absolute++;
   }else{
    long f=(long)at+off;
    if(f<4098||(U)f>rx-4||*(int*)(b+f)!=(long)at-f-4)return 1;
    W prefix=3,copy=copy_width(imp[i].data);
    if(copy){prefix=copy_claim(b,(U)f,copy);if(!prefix)return 1;}
    else if(f<4099||(b[f-3]&0xf8)!=0x48||b[f-2]!=0x8b||(b[f-1]&0xc7)!=5)return 1;
    begin=(U)f-prefix;end=(U)f+4;
   }
   for(W k=0;k<ni;k++)if(end>where[k]&&begin<where[k]+(imp[k].data>=2?148:18))return 1;
   for(W k=0;k<nc;k++)if(end>claims[k]&&begin<ends[k])return 1;
   claims[nc]=begin;ends[nc++]=end;
  }
 }
 // Keep old metadata layout when no extra dynamic relocation is needed.
 U rel_off=absolute?0x1000:0x950,ro_size=absolute?rel_off+24*(ni+absolute):0xb40;
 U ro=page(size),rw=ro+page(ro_size),rva=page(maxva),wva=rva+page(ro_size);
 if(rw+4096>limit||wva+4096>0x00007fffffffffffUL)return 1;
 B*r=b+ro;B*str=r+0x100;U*dyn=(U*)(b+rw);W nt=0;
 bytes(r,(const B*)interp,sizeof interp);
 for(W i=0;i<libcount;i++){liboff[i]=addstr(str,&stri,libs[i]);tag(dyn,&nt,1,liboff[i]);}
 W*hash=(W*)(r+0x900);hash[0]=1;hash[1]=ni+1;hash[2]=1;
 for(W i=0;i+1<ni;i++)hash[4+i]=i+2; // chain[0] and last remain zero
 H*vs=(H*)(r+0xa20);U*rela=(U*)(r+rel_off);W nr=ni;
 for(W i=0;i<ni;i++){
  I *a=&imp[i];a->so=addstr(str,&stri,a->sym);
  if(a->ver)a->vo=addstr(str,&stri,a->ver);
  B*sy=r+0x800+24*(i+1);*(W*)sy=a->so;sy[4]=(B)(weak(a->data)?0x20+(a->data==3?1:(a->data==4||a->data==10)?2:0):(a->data==1||a->data==2)?0x11:a->data==7?0x16:0x12);
  U slot=wva+0x300+i*8;W copy=copy_width(a->data);
  if(copy){
   sy[4]=0x11;*(H*)(sy+6)=1;*(U*)(sy+8)=slot;*(U*)(sy+16)=copy;
  }
  rela[i*3]=slot;rela[i*3+1]=((U)(i+1)<<32)|(copy?5:a->data==7?18:6);
  vs[i+1]=(H)(a->ver?i+2:1);U at=where[i];
  if(a->data>=2){
   W n=*(H*)(b+at+18);
   for(W j=0;j<n;j++){
    W encoded=*(W*)(b+at+20+4*j);
    if((encoded&0xc0000000U)==0x40000000U){
     U f=at+(encoded&0x3fffffffU);
     if(copy)*(U*)(b+f)=slot+*(U*)(b+f);
     else{rela[3*nr]=0x400000+f;rela[3*nr+1]=((U)(i+1)<<32)|1;rela[3*nr+2]=*(U*)(b+f);*(U*)(b+f)=0;nr++;}
    }else{
     U f=(U)((long)at+(int)encoded);if(rel32(b+f,slot,0x400000+f+4))return 1;
    }
   }
   for(W j=0;j<148;j++)b[at+j]=0;
   // Direct transfers and address-taking loads share one loader GOT slot.
   if(a->data==6||a->data==10){b[at]=0xff;b[at+1]=0x25;if(rel32(b+at+2,slot,0x400000+at+6))return 1;}
  }
  else if(a->data){b[at]=0x48;b[at+1]=0x8b;b[at+2]=0x05;if(rel32(b+at+3,slot,0x400000+at+7))return 1;b[at+7]=0xc3;}
  else{b[at]=0xff;b[at+1]=0x25;if(rel32(b+at+2,slot,0x400000+at+6))return 1;}
 }
 tag(dyn,&nt,5,rva+0x100);tag(dyn,&nt,10,stri);tag(dyn,&nt,6,rva+0x800);
 tag(dyn,&nt,11,24);tag(dyn,&nt,4,rva+0x900);tag(dyn,&nt,7,rva+rel_off);
 tag(dyn,&nt,8,nr*24);tag(dyn,&nt,9,24);
 if(versioned){
  B*vn=r+0xa40,*prev=0;W nneed=0;
  for(W d=0;d<libcount;d++){
   W cnt=0;for(W i=0;i<ni;i++)if(imp[i].d==d&&imp[i].ver)cnt++;
   if(!cnt)continue;
   if(prev)*(W*)(prev+12)=(W)(vn-prev);
   *(H*)vn=1;*(H*)(vn+2)=(H)cnt;*(W*)(vn+4)=liboff[d];*(W*)(vn+8)=16;
   prev=vn;vn+=16;
   for(W i=0;i<ni;i++)if(imp[i].d==d&&imp[i].ver){
    *(W*)vn=elfhash(imp[i].ver);*(H*)(vn+6)=(H)(i+2);*(W*)(vn+8)=imp[i].vo;
    *(W*)(vn+12)=--cnt?16:0;vn+=16;
   }
   nneed++;
  }
  tag(dyn,&nt,0x6ffffff0,rva+0xa20);tag(dyn,&nt,0x6ffffffe,rva+0xa40);tag(dyn,&nt,0x6fffffff,nneed);
 }
 if(tls)tag(dyn,&nt,30,16); // DT_FLAGS / DF_STATIC_TLS
 tag(dyn,&nt,0,0);
 for(U i=count;i>0;i--)tab[i+1]=tab[i-1];
 ph(&tab[0],6,4,64,0x400040,(count+5)*56,8);ph(&tab[1],3,4,ro,rva,sizeof interp,1);
 ph(&tab[count+2],1,4,ro,rva,ro_size,4096);ph(&tab[count+3],1,6,rw,wva,0x300+8*ni,4096);
 ph(&tab[count+4],2,6,rw,wva,nt*16,8);*(H*)(b+56)=count+5;
 U len=rw+0x300+8*ni;while(len){long n=call(1,1,(long)b,len,0,0,0);if(n==-4)continue;if(n<=0)return 1;len-=(U)n;b+=n;}
 return 0;
}
__attribute__((used)) void start(U*sp){
 const char*const*v=(const char*const*)(sp+1);I imp[8];W n=0;U argc=*sp;
 if((argc==4||argc==6)&&!eq(v[2],"--imports")){
  imp[0]=(I){v[2],v[3],0,0,0,0,0};n=1;
  if(argc==6){imp[1]=(I){v[4],v[5],0,0,0,0,0};n=eq(v[3],v[5])?0:2;}
 }
 else if(argc>=7&&argc<=35&&(argc-3)%4==0&&eq(v[2],"--imports")){
  n=(W)(argc-3)/4;
  for(W i=0;i<n;i++){const char*const*a=v+3+4*i;int data=eq(a[2],"weak-call")?10:eq(a[2],"copy1")?11:eq(a[2],"copy2")?12:eq(a[2],"copy4")?8:eq(a[2],"copy8")?9:eq(a[2],"tls")?7:eq(a[2],"func-pointer")?6:eq(a[2],"weak-object")?3:eq(a[2],"weak-func")?4:eq(a[2],"weak-notype")?5:eq(a[2],"object")?2:eq(a[2],"data");if(!data&&!eq(a[2],"func")){n=0;break;}imp[i]=(I){a[0],a[1],eq(a[3],"-")?0:a[3],0,0,0,data};}
 }
 call(60,n?emit(v[1],imp,n):1,0,0,0,0,0);__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start\n ud2\n");
