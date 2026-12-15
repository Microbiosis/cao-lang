#include "ua-direct.h"
/* UA1 native integer, decimal, array and byte services. */
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

enum { OK, NOT_FOUND, INVALID, RANGE, STATE, TYPE, ARITH, HOST, LIMIT };
#define UA_RESULT_MAX ((size_t)8*1024*1024-2)

static uint16_t get16(const uint8_t *p) {return (uint16_t)(p[0]|((unsigned)p[1]<<8));}
static int32_t signed16(const uint8_t*p) {uint16_t x=get16(p); return x>32767?(int32_t)x-65536:(int32_t)x;}
static void put16(uint8_t*p,uint16_t x){p[0]=(uint8_t)x;p[1]=(uint8_t)(x>>8);}
static void put32(uint8_t*p,uint32_t x){for(unsigned i=0;i<4;++i)p[i]=(uint8_t)(x>>(i*8));}
static unsigned copy(const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    uint8_t*q=malloc(n?n:1);
    if(!q)return HOST;
    if(n)memcpy(q,p,n);
    *out=q;*z=n;return OK;
}
static unsigned value16(unsigned tag,uint16_t v,uint8_t**out,size_t*z){
    uint8_t r[3]={(uint8_t)tag,0,0};put16(r+1,v);return copy(r,3,out,z);
}
static unsigned order(int v,uint8_t**out,size_t*z){
    uint8_t r[]={7,(uint8_t)(v<0?255:v>0?1:0)};return copy(r,2,out,z);
}
static uint16_t gcd16(uint16_t a,uint16_t b){
    while(b){uint16_t r=(uint16_t)(a%b);a=b;b=r;}return a;
}
static uint16_t isqrt16(uint16_t x){
    unsigned low=0,high=256;
    while(high-low>1){unsigned m=(low+high)/2;if(m*m<=x)low=m;else high=m;}
    return (uint16_t)low;
}
typedef struct {const uint8_t*p;size_t n;} field;
static unsigned scan(const uint8_t*p,size_t n,field*f){
    if(!n)return INVALID;
    size_t k=1;
    switch(*p){
    case 1:case 7:case 8:case 0x30:k=2;break;
    case 2:case 3:case 4:k=3;break;
    case 5:case 6:k=5;break;
    case 9:k=6;break;
    case 0x11:case 0x12:case 0x13:case 0x14:
        if(n<2)return INVALID;
        k=2+(size_t)p[1]*(*p==0x11?1:*p==0x14?4:2);break;
    case 0x15:case 0x16:
        if(n<3)return INVALID;
        k=3+(size_t)p[1]*p[2]*(*p==0x15?1:2);break;
    case 0x20:case 0x21:{
        const uint8_t *e=memchr(p+1,10,n-1);
        if(!e)return INVALID;
        k=(size_t)(e-p)+1;break;
    }
    default:return TYPE;
    }
    if(k>n)return INVALID;
    f->p=p;f->n=k;return OK;
}
static unsigned arguments(const uint8_t*p,size_t n,field*f,size_t argc){
    for(size_t i=0;i<argc;++i){
        unsigned s=scan(p,n,f+i);
        if(s)return s;
        p+=f[i].n;n-=f[i].n;
    }
    return n?INVALID:OK;
}
static unsigned decimal(uint16_t method,field*a,field*b,uint8_t**out,size_t*z){
    const uint8_t *x=a->p+1,*y=b->p+1;
    size_t m=a->n-2,n=b->n-2;
    if(!m||!n)return INVALID;
    for(size_t i=0;i<m;++i)if(x[i]<'0'||x[i]>'9')return INVALID;
    for(size_t i=0;i<n;++i)if(y[i]<'0'||y[i]>'9')return INVALID;
    while(m>1&&*x=='0'){++x;--m;}
    while(n>1&&*y=='0'){++y;--n;}
    int c=m<n?-1:m>n?1:memcmp(x,y,m);
    if(method==2)return order(c,out,z);
    int neg=method==3&&c<0;
    if(neg){const uint8_t *q=x;x=y;y=q;size_t k=m;m=n;n=k;}
    size_t digits=m>n?m:n;
    if(digits>UA_RESULT_MAX-3){
        /* Long leading-zero input remains legal. A large subtraction may cancel. */
        if(method==1 && digits>UA_RESULT_MAX-2)return LIMIT;
    }
    if(digits>SIZE_MAX-4)return LIMIT;
    uint8_t *tmp=malloc(digits+4);
    if(!tmp)return HOST;
    size_t j=digits+2,tail=j;
    int carry=0;
    while(m||n){
        int a0=m?x[--m]-'0':0,b0=n?y[--n]-'0':0;
        int k=method==1?a0+b0+carry:a0-b0-carry;
        carry=method==1?k>=10:k<0;
        if(carry)k+=method==1?-10:10;
        tmp[--j]=(uint8_t)('0'+k);
    }
    if(method==1&&carry)tmp[--j]='1';
    while(j+1<tail&&tmp[j]=='0')++j;
    if(neg)tmp[--j]='-';
    tmp[--j]=0x21;tmp[tail++]='\n';
    size_t w=tail-j;
    if(w>UA_RESULT_MAX){free(tmp);return LIMIT;}
    memmove(tmp,tmp+j,w);
    *out=tmp;*z=w;return OK;
}
static unsigned vectors(uint16_t method,field*a,field*b,uint8_t**out,size_t*z){
    unsigned n=a->p[1]; const uint8_t *x=a->p+2,*y=b->p+2;
    if(!n||n>8||b->p[1]!=n|| (method==4&&n!=3))return RANGE;
    uint8_t r[18];r[1]=(uint8_t)n;
    if(method==4){
        r[0]=0x14;
        for(unsigned i=0;i<3;++i){
            unsigned j=(i+1)%3,k=(i+2)%3;
            int32_t v=(int32_t)x[j]*y[k]-(int32_t)x[k]*y[j];
            put32(r+2+4*i,(uint32_t)v);
        }
        return copy(r,14,out,z);
    }
    if(method==35){
        uint32_t v=0;
        for(unsigned i=0;i<n;++i)v+=(uint32_t)x[i]*y[i];
        return v>65535?ARITH:value16(2,(uint16_t)v,out,z);
    }
    r[0]=(uint8_t)(method==34?0x12:0x13);
    for(unsigned i=0;i<n;++i){
        int v=method==34?x[i]+y[i]:x[i]-y[i];put16(r+2+2*i,(uint16_t)v);
    }
    return copy(r,2+2*n,out,z);
}
static unsigned matrix_values(field*a,field*b,uint16_t*v){
    unsigned rows=a->p[1],k=a->p[2],cols=b->p[2];
    if(!rows||!k||!cols||rows>8||k>8||cols>8||k!=b->p[1])return RANGE;
    for(unsigned i=0;i<rows;++i)for(unsigned j=0;j<cols;++j){
        uint32_t s=0;
        for(unsigned l=0;l<k;++l)s+=(uint32_t)a->p[3+i*k+l]*b->p[3+l*cols+j];
        if(s>65535)return ARITH;
        v[i*cols+j]=(uint16_t)s;
    }
    return OK;
}
static unsigned matmul(field*a,field*b,uint8_t**out,size_t*z){
    uint16_t v[64];unsigned e=matrix_values(a,b,v);
    if(e)return e;
    uint8_t r[131]={0x16,a->p[1],b->p[2]};
    unsigned n=(unsigned)r[1]*r[2];
    for(unsigned i=0;i<n;++i)put16(r+3+2*i,v[i]);
    return copy(r,3+2*n,out,z);
}
static unsigned row_dot(const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    field f[4];unsigned e=arguments(p,n,f,4);
    if(e)return e;
    if(*f[0].p!=0x15||*f[1].p!=0x15||*f[2].p!=1||*f[3].p!=0x11)return TYPE;
    unsigned row=f[2].p[1],cols=f[3].p[1];
    if(row>=f[0].p[1]||!cols||cols>8||cols!=f[1].p[2])return RANGE;
    uint16_t v[64];e=matrix_values(f,f+1,v);
    if(e)return e;
    uint32_t a=0;
    for(unsigned j=0;j<cols;++j){
        uint16_t x=v[row*cols+j];if(x>255)return RANGE;
        a+=(uint32_t)x*f[3].p[2+j];
    }
    return a>65535?ARITH:value16(2,(uint16_t)a,out,z);
}
static unsigned bytes(uint16_t m,const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    if(m<1||m>7)return NOT_FOUND;
    if(m==6){
        if(n<2)return INVALID;
        if(p[0]!=0x11)return TYPE;
        if(n!=(size_t)2+p[1])return INVALID;
        unsigned s=0;for(size_t j=2;j<n;++j)s+=p[j];
        const uint8_t r[]={1,(uint8_t)s};return copy(r,2,out,z);
    }
    if(m==7){
        static const char hex[]="0123456789ABCDEF";
        if(n!=2)return INVALID;
        if(p[0]!=1)return TYPE;
        const uint8_t r[]={(uint8_t)hex[p[1]>>4],(uint8_t)hex[p[1]&15]};
        return copy(r,2,out,z);
    }
    if(n!=4)return INVALID;
    if(p[0]!=1||p[2]!=1)return TYPE;
    unsigned a=p[1],b=p[3];
    if(m==4){
        const uint8_t r[]={1,(uint8_t)(b?a/b:0),1,(uint8_t)(b?a%b:a)};
        return copy(r,4,out,z);
    }
    if(m==5)return order((int)a-(int)b,out,z);
    const uint8_t r[]={1,(uint8_t)(m==1?a+b:m==2?a-b:a*b)};
    return copy(r,2,out,z);
}
static unsigned numbers(uint16_t m,const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    unsigned tag,arity=2;
    if(m>=1&&m<=3)tag=0x20;
    else if(m==10)tag=0x15;
    else if(m==4||(m>=34&&m<=36))tag=0x11;
    else if(m>=20&&m<=26){tag=3;if(m==20||m==25)arity=1;}
    else if(m>=27&&m<=33){tag=2;if(m==31)arity=1;}
    else return NOT_FOUND;
    field f[2];unsigned e=arguments(p,n,f,arity);
    if(e)return e;
    if(*f[0].p!=tag||(arity==2&&*f[1].p!=tag))return TYPE;
    if(tag==0x20)return decimal(m,f,f+1,out,z);
    if(tag==0x11)return vectors(m,f,f+1,out,z);
    if(tag==0x15)return matmul(f,f+1,out,z);
    if(tag==3){
        int32_t a=signed16(f[0].p+1),b=arity==1?0:signed16(f[1].p+1),v=0;
        switch(m){
        case 20:v=a<0?-a:a;break;
        case 21:case 24:case 26:{
            uint8_t r[3]={3};
            unsigned rc=ua_i16_binary(m==21?1:m==24?2:3,f[0].p+1,f[1].p+1,r+1);
            return rc?rc:copy(r,sizeof r,out,z);
        }
        case 22:return order(a-b,out,z);
        case 23:{
            if(!b || (a==-32768&&b==-1))return ARITH;
            uint8_t r[]={6,0,0,0,0};put16(r+1,(uint16_t)(a/b));put16(r+3,(uint16_t)(a%b));
            return copy(r,5,out,z);
        }
        case 25:v=-a;break;
        default:return NOT_FOUND;
        }
        return v<-32768||v>32767?ARITH:value16(3,(uint16_t)v,out,z);
    }
    uint32_t a=get16(f[0].p+1),b=arity==1?0:get16(f[1].p+1),v=0;
    switch(m){
    case 27:v=a+b;break;
    case 28:return order(a<b?-1:a>b?1:0,out,z);
    case 29:{
        if(!b)return ARITH;
        uint8_t r[]={5,0,0,0,0};put16(r+1,(uint16_t)(a/b));put16(r+3,(uint16_t)(a%b));
        return copy(r,5,out,z);
    }
    case 30:v=gcd16((uint16_t)a,(uint16_t)b);break;
    case 31:v=isqrt16((uint16_t)a);break;
    case 32:v=a*b;break;
    case 33:if(a<b)return ARITH;v=a-b;break;
    default:return NOT_FOUND;
    }
    return v>65535?ARITH:value16(2,(uint16_t)v,out,z);
}
unsigned ua_i16_binary(unsigned op,const uint8_t*a,const uint8_t*b,uint8_t*d){
    int32_t x=ua_get_i16(a),y=ua_get_i16(b),v=0;
    if(op==1)v=x+y;else if(op==2)v=x*y;else if(op==3)v=x-y;else return NOT_FOUND;
    if(v<-32768||v>32767)return ARITH;
    ua_put16(d,(uint16_t)v);return OK;
}

unsigned ua_int(uint16_t service,uint16_t method,const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    *out=NULL;*z=0;
    if(service==9)return bytes(method,p,n,out,z);
    if(service==1)return numbers(method,p,n,out,z);
    if(service==8&&method==3)return row_dot(p,n,out,z);
    if(service==8&&method==1){
        if(n!=6)return INVALID;
        if(p[0]!=3||p[3]!=3)return TYPE;
        int32_t a=signed16(p+1),b=signed16(p+4);
        return value16(2,gcd16((uint16_t)(a<0?-a:a),(uint16_t)(b<0?-b:b)),out,z);
    }
    return NOT_FOUND;
}
