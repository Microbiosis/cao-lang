/* Direct standard-library services for the native provider. */
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ua-direct.h"

enum { LIMIT=8388608, OK=0, NOT_FOUND=1, INVALID=2, RANGE=3, STATE=4,
       TYPE=5, ARITHMETIC=6, BACKEND=7, TOO_LARGE=8 };
typedef struct { uint16_t values[16]; uint8_t valid[16]; } U;
static uint16_t u16(const uint8_t *p){return (uint16_t)((unsigned)p[0]|(unsigned)p[1]<<8);}
static void put16(uint8_t*p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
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
    if(s==10||s==11)return ua_spatial(s,m,p,n,out,z);
    return NOT_FOUND;
}
void *cao_builtin_open(void) { return calloc(1, sizeof(U)); }
int cao_builtin_invoke(void *ctx, uint16_t s, uint16_t m, const uint8_t *p,
                       size_t n, uint8_t **out, size_t *z, uint16_t *status) {
    *status=(uint16_t)dispatch(ctx,s,m,p,n,out,z);
    return 0;
}
