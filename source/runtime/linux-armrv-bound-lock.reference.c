// SPDX-License-Identifier: MIT
/* Development reference; distributed tool is reconstructed by a Cao emitter. */
#define locked_ingress legacy_locked_ingress
#include "linux-armrv-prel-lock.reference.c"
#undef locked_ingress

static Q read64(const B *p){return read32(p)|((Q)read32(p+4)<<32);}
static U read16(const B *p){return p[0]|(U)p[1]<<8;}
static int within(Q at,Q len,Q end){return at<=end&&len<=end-at;}
static int same(const B *a,const B *b,U n){
 U d=0;for(U i=0;i<n;i++)d|=a[i]^b[i];return d==0;
}
static const B contract[]="cao-abi-v1\nprovider(u32)->u32\n";
static const B *section(const B *p,Q base,U sections,U i){
 return i<sections?p+base+64*i:0;
}
static int binding(const B *p,U n,U machine){
 if(!acceptable(p,n,machine)||read16(p+58)!=64)return 0;
 Q base=read64(p+40); U count=read16(p+60);
 if(!count||!within(base,64ull*count,n))return 0;
 U def=0, text=0, table=0;
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i);
  if(read32(s+4)!=2)continue;
  Q off=read64(s+24),len=read64(s+32);
  const B *st=section(p,base,count,read32(s+40));
  if(!st||read32(st+4)!=3||read64(s+56)!=24||len%24||!within(off,len,n))return 0;
  Q names=read64(st+24), size=read64(st+32);
  if(!within(names,size,n))return 0;
  for(U j=1;j<len/24;j++){
   const B *sym=p+off+24*j; U name=read32(sym);
   if(!within(name,9,size)||!same(p+names+name,(const B*)"provider",9))continue;
   U k=read16(sym+6);const B *cs=section(p,base,count,k);
   if(def||!k||!cs||sym[4]!=0x12||sym[5]!=0||read32(cs+4)!=1||read64(cs+8)!=6)return 0;
   Q value=read64(sym+8),lenfn=read64(sym+16),sizecs=read64(cs+32);
   if(!lenfn||(value&3)||!within(value,lenfn,sizecs)||!within(read64(cs+24),sizecs,n))return 0;
   def=j;text=k;table=i;
  }
 }
 if(!def)return 0;
 U hit=0;
 for(U i=1;i<count;i++){
  const B *s=section(p,base,count,i);
  if(read32(s+4)!=4||read32(s+44)!=text)continue;
  Q off=read64(s+24),len=read64(s+32);
  if(read32(s+40)!=table||read64(s+56)!=24||len!=24||!within(off,len,n))return 0;
  const B *r=p+off;
  if(read64(r+16)!=0||read32(r+12)!=def||read32(r+8)!=(machine==183?261:57)||++hit!=1)return 0;
 }
 return hit==1;
}
enum { INPUT=0x31494243, LOCKED=0x314c4243, LIMIT_SOURCE=65536 };
long locked_ingress(const long *sp){
#if defined(__aarch64__)
 const U machine=183;
#else
 const U machine=243;
#endif
 U mint=*sp==2;
 if(mint){const B *a=(const B*)sp[2],*b=(const B*)"--author";while(*b&&*a==*b){++a;++b;}if(*a||*b)return 1;}
 else if(*sp!=1)return 1;
 B header[20], dig[192], expected[192], tail;
 if(read_exact(header,mint?16:20)||read32(header)!=(mint?INPUT:LOCKED))return 1;
 const B *lens=header+(mint?4:8);
 U sn=read32(lens),an=read32(lens+4),on=read32(lens+8);
 if(!sn||sn>LIMIT_SOURCE||an!=sizeof contract-1||on<64||on>MAX_OBJECT)return 1;
 if(!mint&&(read32(header+4)!=machine||read_exact(expected,sizeof expected)))return 1;
 U total=sn+an+on;
 long m=sc(222,0,total,3,0x22,-1,0);if(m<0)return 1;
 B *buf=(B*)m,*abi=buf+sn,*obj=abi+an;
 if(read_exact(buf,total)||io(63,0,&tail,1)!=0||!same(abi,contract,an))return 1;
 hexsha(buf,sn,dig);hexsha(abi,an,dig+64);hexsha(obj,on,dig+128);
 if(!mint&&!same(dig,expected,sizeof dig))return 1;
 if(!binding(obj,on,machine))return 1;
 if(mint){
  write32(header,LOCKED);write32(header+4,machine);
  write32(header+8,sn);write32(header+12,an);write32(header+16,on);
  return write_exact(header,20)||write_exact(dig,sizeof dig)||write_exact(buf,total)?1:2;
 }
 long fd=sc(279,(long)"cao-bound-object",3,0,0,0,0);
 if(fd<3)return 1;
 for(U i=0;i<on;){long w=io(64,fd,obj+i,on-i);if(w<=0)return 1;i+=(U)w;}
 if(sc(25,fd,1033,15,0,0,0)||sc(62,fd,0,0,0,0,0)||sc(24,fd,0,0,0,0,0))return 1;
 return sc(57,fd,0,0,0,0,0)||sc(215,m,total,0,0,0,0)?1:0;
}
