/* UA1 public broker. Package paths are selected from compiled-in catalogs. */
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#endif
#include "cao-host.h"
#include "ua-direct.h"

enum { LIMIT=8388608, OK=0, NOT_FOUND=1, INVALID=2, RANGE=3, STATE=4,
       TYPE=5, ARITHMETIC=6, BACKEND=7, TOO_LARGE=8 };
static const uint8_t ua[4]={'C','U',1,0};
typedef struct { uint16_t values[16]; uint8_t valid[16]; } U;
typedef struct { const char *name; unsigned argc; } Math;
static const Math math[]={
 {"bigadd",2},{"bigcmp",2},{"bigsub",2},{"cross3",2},{"fadd",2},{"fcmp",2},
 {"fdiv",2},{"fmul",2},{"fsub",2},{"matmul",2},{"rabs",1},{"rceil",1},
 {"rconst",1},{"rfloor",1},{"rneg",1},{"rround",1},{"rsign",1},{"rsqrt",1},
 {"rtrunc",1},{"sabs",1},{"sadd",2},{"scmp",2},{"sdivmod",2},{"smul",2},
 {"sneg",1},{"ssub",2},{"uadd",2},{"ucmp",2},{"udivmod",2},{"ugcd",2},
 {"uisqrt",1},{"umul",2},{"usub",2},{"vadd",2},{"vdot",2},{"vsub",2}
};
typedef struct { unsigned id; const char *name; unsigned argc; } Interop;
static const Interop inop[]={
 {0x40,"vars.set",2},{0x41,"vars.get",1},{0x42,"vars.clear",1},
 {0x43,"vars.has",1},{0x44,"vars.copy",2},{0x45,"vars.reset",0},
 {0x48,"types.validate",1},{0x49,"types.cast",2},{0x4a,"types.width",1},{0x50,"fn.call",3},{0x58,"interop.checked_add",2}
};
static uint16_t u16(const uint8_t *p){return (uint16_t)((unsigned)p[0]|(unsigned)p[1]<<8);}
static uint32_t u32(const uint8_t *p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put16(uint8_t*p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
static void put32(uint8_t*p,uint32_t v){for(unsigned i=0;i<4;++i)p[i]=(uint8_t)(v>>(8*i));}
static unsigned copy(const uint8_t*p,size_t n,uint8_t **out,size_t*z){
    if(n>LIMIT-2u)return TOO_LARGE;
    if(n){
        *out=malloc(n);
        if(!*out)return BACKEND;
        memcpy(*out,p,n);
    }
    *z=n;return OK;
}
static int is_scalar(uint8_t b){return b==1||b==2||b==3||b==8;}
static size_t width(uint8_t t){return (t==2 || t==3)?2:1;}
static unsigned scalar(const uint8_t*p,size_t n,size_t *used,uint8_t *tag,uint16_t *v){
    if(!n)return INVALID;
    if(!is_scalar(*p))return TYPE;
    *tag=*p;
    *used=width(*p)+1u;
    if(*used>n)return INVALID;
    *v=*used==3?u16(p+1):p[1];
    if(*p==8 && *v>1)return INVALID;
    return OK;
}
static unsigned ret_scalar(uint8_t tag,uint16_t v,uint8_t **out,size_t *z){
    uint8_t b[]={tag,(uint8_t)v,(uint8_t)(v>>8)};
    return copy(b,width(tag)+1,out,z);
}
static int i16(uint16_t v){return v<32768u?(int)v:(int)v-65536;}
static unsigned state(U*u,uint16_t m,const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    if(m==0x45){
        if(n)return INVALID;
        memset(u->valid,0,sizeof u->valid);return OK;
    }
    if(m>=0x40&&m<=0x44){
        size_t need=m==0x40?5:m==0x44?4:2;
        if(n!=need)return INVALID;
        if(p[0]!=1 || (m==0x40&&p[2]!=2) || (m==0x44&&p[2]!=1))return TYPE;
        unsigned slot=p[1],dst=m==0x44?p[3]:slot;
        if(slot>=16||dst>=16)return RANGE;
        uint16_t v=u->values[slot];
        unsigned e=OK;
        switch(m){
          case 0x40:v=u16(p+3);break;
          case 0x41:case 0x44:if(!u->valid[slot])return STATE;break;
          case 0x42:v=0;break;
          case 0x43:return ret_scalar(8,u->valid[slot],out,z);
        }
        e=ret_scalar(2,v,out,z);
        if(!e&&(m==0x40||m==0x44)){u->valid[dst]=1;u->values[dst]=v;}
        if(!e&&m==0x42)u->valid[slot]=0;
        return e;
    }
    if(m==0x48 || m==0x49){
        size_t used=0;uint8_t tag=0;uint16_t raw=0;
        unsigned e=scalar(p,n,&used,&tag,&raw);
        if(e)return e;
        if(m==0x48)return n==used?ret_scalar(tag,raw,out,z):INVALID;
        if(n!=used+2)return INVALID;
        if(p[used]!=1||!is_scalar(p[used+1]))return TYPE;
        int v=tag==3?i16(raw):(int)raw;
        uint8_t t=p[used+1];
        if((t==8&&(v<0||v>1))||(t==1&&(v<0||v>255))||
           (t==2&&v<0)||(t==3&&v>32767))return RANGE;
        return ret_scalar(t,(uint16_t)v,out,z);
    }
    if(m==0x4a){
        if(n!=2)return INVALID;
        if(p[0]!=1||!is_scalar(p[1]))return TYPE;
        return ret_scalar(1,(uint16_t)width(p[1]),out,z);
    }
    if(m==0x50){
        if(n!=8)return INVALID;
        if(p[0]!=1||p[2]!=2||p[5]!=2)return TYPE;
        uint16_t a=u16(p+3),b=u16(p+6),x=0,y=0;uint8_t flag=0;
        switch(p[1]){
          case 1:{uint32_t v=(uint32_t)a+b;x=(uint16_t)v;flag=(uint8_t)(v>65535u);break;}
          case 2:x=(uint16_t)(a-b);flag=(uint8_t)(a<b);break;
          case 3:x=(uint16_t)((uint32_t)a*b);break;
          case 4:x=(uint16_t)(a<b?1:a>b?2:0);break;
          case 5:x=a;break;
          case 6:x=b;y=a;break;
          default:return NOT_FOUND;
        }
        uint8_t r[6]={9,0,0,0,0,flag};put16(r+1,x);put16(r+3,y);
        return copy(r,sizeof r,out,z);
    }
    if(m==0x58){
        if(!n)return INVALID;
        unsigned off=p[0]==0x30?2:3;
        if(n!=off+3u)return INVALID;
        if((p[0]!=0x30&&p[0]!=2)||p[off]!=2)return TYPE;
        if(off==2&&p[1]>=16)return RANGE;
        if(off==2&&!u->valid[p[1]])return STATE;
        uint32_t a=off==2?u->values[p[1]]:u16(p+1);
        uint32_t v=a+u16(p+off+1);
        return v>65535u?RANGE:ret_scalar(2,(uint16_t)v,out,z);
    }
    return NOT_FOUND;
}
static int hex(uint8_t c){
    if(c>='0'&&c<='9')return c-'0';
    if(c>='A'&&c<='F')return 10+c-'A';
    if(c>='a'&&c<='f')return 10+c-'a';
    return -1;
}
static unsigned pipe_direct(uint16_t m,const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    if(m<1||m>4)return NOT_FOUND;
    if(n>65536u)return TOO_LARGE;
    if(m==1)return copy(p,n,out,z);
    uint8_t*r=n?malloc(n):NULL;
    if(n&&!r)return BACKEND;
    size_t len=0;
    int high=-1;
    for(size_t i=0;i<n;++i){
        uint8_t c=p[i];
        if(m==2){if(c)r[len++]=c;}
        else if(m==3)r[len++]=(uint8_t)~c;
        else{
            if(c==' '||c=='\t'||c=='\r'||c=='\n')continue;
            int d=hex(c);
            if(d<0){free(r);return INVALID;}
            if(high<0)high=d;
            else{r[len++]=(uint8_t)((high<<4)|d);high=-1;}
        }
    }
    if(high>=0){free(r);return INVALID;}
    *out=r;*z=len;return OK;
}
static unsigned dispatch(U*u,uint16_t s,uint16_t m,const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    if(n>LIMIT)return TOO_LARGE;
    if(s==1){
        if((m>=5&&m<=9)||(m>=11&&m<=19))return ua_float(s,m,p,n,out,z);
        return ua_int(s,m,p,n,out,z);
    }
    if(s==2)return state(u,m,p,n,out,z);
    if(s==3)return pipe_direct(m,p,n,out,z);
    if(s==4)return ua_ct(m,p,n,out,z);
    if(s==5)return ua_cr(m,p,n,out,z);
    if(s==6||s==7)return ua_concurrency(s,m,p,n,out,z);
    if(s==8&&m==2)return ua_float(s,m,p,n,out,z);
    if(s==8||s==9)return ua_int(s,m,p,n,out,z);
    return NOT_FOUND;
}
static int callback(void*ctx,uint16_t s,uint16_t m,const uint8_t*p,size_t n,uint16_t*status,uint8_t**out,size_t*z){
    *out=NULL;*z=0;
    *status=(uint16_t)dispatch(ctx,s,m,p,n,out,z);
    if(!*status && (*z>LIMIT-2u || (*z && !*out))) *status=TOO_LARGE;
    if(*status){free(*out);*out=NULL;*z=0;}
    return 0;
}
static int writeall(const void*p,size_t n){return !n || fwrite(p,1,n,stdout)==n;}
static int response(uint16_t s,uint16_t m,uint16_t status,const uint8_t*p,size_t n){
    uint8_t h[14];memcpy(h,ua,4);put16(h+4,s);put16(h+6,m);put32(h+8,(uint32_t)n+2);
    put16(h+12,status);
    return writeall(h,sizeof h) && writeall(p,n) && !fflush(stdout);
}
static int serve(U *u){
    uint8_t h[12];
    for(;;){
        size_t got=fread(h,1,sizeof h,stdin);
        if(!got)return ferror(stdin)?2:0;
        if(got!=sizeof h || memcmp(h,ua,4))return 1;
        uint16_t s=u16(h+4),m=u16(h+6);
        size_t n=u32(h+8),z=0;
        if(n>LIMIT){(void)response(s,m,TOO_LARGE,NULL,0);return 1;}
        uint8_t *p=n?malloc(n):NULL,*r=NULL;uint16_t st=OK;
        if(n && !p){(void)response(s,m,BACKEND,NULL,0);return 2;}
        if(n && fread(p,1,n,stdin)!=n){free(p);(void)response(s,m,INVALID,NULL,0);return 1;}
        if(callback(u,s,m,p,n,&st,&r,&z)){free(p);free(r);return 2;}
        int ok=response(s,m,st,r,z);free(p);free(r);if(!ok)return 2;
    }
}
static int run(U*u,const char *file){
    size_t name_len=strlen(file);
    if(name_len<4 || strcmp(file+name_len-4,".cao"))return cao_host_run(file,callback,u);
    FILE*f=fopen(file,"rb");
    if(!f){fputs("cannot open Cao source\n",stderr);return 2;}
    const size_t cap=4u*1024u*1024u;
    uint8_t *p=malloc(cap+1),*r=NULL;
    if(!p){fclose(f);return 2;}
    size_t n=fread(p,1,cap+1,f);
    int failed=ferror(f);fclose(f);
    if(failed || n>cap){free(p);fputs("cannot read Cao source or source too large\n",stderr);return 2;}
    size_t z=0;
    int e=ua_assemble(p,n,&r,&z);
    free(p);
    if(e){fputs("cannot assemble Cao source to CVM2\n",stderr);return e;}
    int code=cao_host_run_bytes(r,z,callback,u);
    free(r);return code;
}
typedef struct { uint16_t service,method;const char*name; } Named;
static const Named named[]={
 {3,1,"pipe.copy"},{3,2,"pipe.drop_zero"},{3,3,"pipe.invert"},{3,4,"pipe.from_hex"},
 {4,1,"typecheck.check"},{5,1,"coroutine.run"},{6,1,"async.batch"},{7,1,"parallel.batch"},
 {8,1,"compute.gcd_i16"},{8,2,"compute.root_square"},{8,3,"compute.row_dot"},
 {9,1,"byte.add"},{9,2,"byte.sub"},{9,3,"byte.mul"},{9,4,"byte.divmod"},
 {9,5,"byte.cmp"},{9,6,"byte.sum"},{9,7,"byte.hex"}
};
static int find_name(const char *name,uint16_t *s,uint16_t *m){
    if(!strncmp(name,"number.",7))
        for(unsigned i=0;i<sizeof math/sizeof *math;++i)if(!strcmp(name+7,math[i].name)){
            *s=1;*m=(uint16_t)(i+1);return 1;
        }
    for(unsigned i=0;i<sizeof inop/sizeof *inop;++i)if(!strcmp(name,inop[i].name)){
        *s=2;*m=(uint16_t)inop[i].id;return 1;
    }
    for(unsigned i=0;i<sizeof named/sizeof *named;++i)if(!strcmp(name,named[i].name)){
        *s=named[i].service;*m=named[i].method;return 1;
    }
    return 0;
}
static int one_call(U*u,const char*name){
    uint16_t s=0,m=0,st=OK;
    if(!find_name(name,&s,&m)){fputs("unknown UA1 method name\n",stderr);return 1;}
    uint8_t *p=malloc(LIMIT+1u),*r=NULL;
    if(!p)return 2;
    size_t n=fread(p,1,LIMIT+1u,stdin),z=0;
    if(ferror(stdin))st=BACKEND;
    else if(n>LIMIT)st=TOO_LARGE;
    else if(callback(u,s,m,p,n,&st,&r,&z))st=BACKEND;
    int ok=response(s,m,st,r,z);
    free(p);free(r);
    return !ok || st==BACKEND?2:st?1:0;
}
static void list(void){
    puts("service\tmethod\tname");
    for(unsigned i=0;i<sizeof math/sizeof *math;++i)printf("1\t%u\tnumber.%s\n",i+1,math[i].name);
    for(unsigned i=0;i<sizeof inop/sizeof *inop;++i)printf("2\t%u\t%s\n",inop[i].id,inop[i].name);
    for(unsigned i=0;i<sizeof named/sizeof *named;++i)printf("%u\t%u\t%s\n",named[i].service,named[i].method,named[i].name);
}
int main(int argc,char **argv){
#ifdef _WIN32
    if(_setmode(_fileno(stdin),_O_BINARY)==-1 || _setmode(_fileno(stdout),_O_BINARY)==-1)return 2;
#endif
    if(argc==2 && !strcmp(argv[1],"--version")){puts("cao-unified 0.2.0 (UA1 direct)");return ferror(stdout)?2:0;}
    if(argc==2 && !strcmp(argv[1],"list")){list();return ferror(stdout)?2:0;}
    U u={{0},{0}};
    if(argc==2 && !strcmp(argv[1],"serve"))return serve(&u);
    if(argc==3 && !strcmp(argv[1],"call"))return one_call(&u,argv[2]);
    if(argc==3 && !strcmp(argv[1],"run"))return run(&u,argv[2]);
    fputs("usage: cao-unified list | call service.method | serve | run file.cao|file.cvm\n",stderr);return 2;
}
