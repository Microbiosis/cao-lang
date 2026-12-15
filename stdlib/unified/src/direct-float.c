#include "ua-direct.h"
/* Direct UA1 Cao-F16 and real operations. SPDX-License-Identifier: MIT */
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { F_OK, F_UNKNOWN, F_INVALID, F_RANGE, F_STATE, F_TYPE, F_ARITH, F_BACKEND };
typedef struct { unsigned m; int e; int neg; } Float;
static const Float zero_value={0,0,0};

static int decode(const uint8_t *p,Float *f) {
    if(!p[0]&&!p[1]) { *f=zero_value;return 1; }
    if(p[0]<128 || !(p[1]&127)) return 0;
    *f=(Float){p[0], (int)(p[1]&127)-64, !!(p[1]&128)};
    return 1;
}
static void encode(uint8_t *p,Float f) {
    p[0]=4; p[1]=(uint8_t)f.m;
    p[2]=f.m?(uint8_t)((f.e+64)|(f.neg?128:0)):0;
}
/* x = signed num / den * 2^power. The bounded mantissas and aligned add
   give num <= 130815, den <= 255, so integer normalization is exact. */
static unsigned norm(uint64_t num,uint64_t den,int power,int neg,Float *result) {
    if(!num) { *result=zero_value;return F_OK; }
    int exponent=power;
    while(num<den) { num*=2; --exponent; }
    while(num>=den*2) { den*=2; ++exponent; }
    num*=128;
    uint64_t m=num/den, remainder=num%den;
    if(remainder*2>den || (remainder*2==den && (m&1))) ++m;
    if(m==256) { m=128; ++exponent; }
    if(exponent < -63 || exponent > 63) return F_ARITH;
    *result=(Float){(unsigned)m,exponent,neg};
    return F_OK;
}
static int mag_cmp(Float a,Float b) {
    if(!a.m||!b.m) return (a.m>0)-(b.m>0);
    if(a.e!=b.e) return (a.e>b.e)-(a.e<b.e);
    return (a.m>b.m)-(a.m<b.m);
}
static int cmp(Float a,Float b) {
    if(a.neg!=b.neg) return a.neg?-1:1;
    int r=mag_cmp(a,b);
    return a.neg?-r:r;
}
static unsigned add(Float a,Float b,Float *r) {
    if(!a.m) { *r=b;return F_OK; }
    if(!b.m) { *r=a;return F_OK; }
    if(a.e<b.e) { Float tmp=a;a=b;b=tmp; }
    unsigned gap=(unsigned)(a.e-b.e);
    /* The shortest step beneath a power of 2 is half the current ULP.
       A term beyond this exponent gap is below even that rounding midpoint. */
    if(gap>=10) { *r=a;return F_OK; }
    int64_t v=(int64_t)a.m<<gap;
    if(a.neg)v=-v;
    v+=b.neg?-(int64_t)b.m:(int64_t)b.m;
    return norm((uint64_t)(v<0?-v:v),1,b.e-7,v<0,r);
}
static unsigned multiply(Float a,Float b,Float *r) {
    return norm((uint64_t)a.m*b.m,1,a.e+b.e-14,a.neg^b.neg,r);
}
int ua_f16_valid(const uint8_t *p) {
    Float f;return decode(p,&f);
}
unsigned ua_f16_binary(unsigned op,const uint8_t *x,const uint8_t *y,uint8_t *d) {
    Float a,b,r;
    if(!decode(x,&a)||!decode(y,&b))return F_INVALID;
    if(op==3&&b.m)b.neg^=1;
    unsigned err=op==2?multiply(a,b,&r):(op==1||op==3)?add(a,b,&r):F_UNKNOWN;
    if(!err){uint8_t enc[3];encode(enc,r);memcpy(d,enc+1,2);}
    return err;
}

static unsigned square_root(Float a,Float *r) {
    if(a.neg) return F_RANGE;
    if(!a.m) { *r=zero_value;return F_OK; }
    /* E=2*e+parity with parity 0 or 1 (including negative exponents).
       Scale to an integer radicand whose square root is the new mantissa. */
    int e=a.e/2; if(a.e<0 && a.e%2) --e;
    unsigned rad=a.m<<(7+(a.e-2*e));
    unsigned lo=128, hi=256;
    while(lo+1<hi) {
        unsigned m=(lo+hi)/2;
        if(m*m<=rad) lo=m;else hi=m;
    }
    /* Midpoint lies at (2*lo+1)^2 / 4; integer rad can't equal it. */
    if(rad*4>(2*lo+1)*(2*lo+1)) ++lo;
    if(lo==256) { lo=128; ++e; }
    *r=(Float){lo,e,0};
    return F_OK;
}
static unsigned integer_round(Float a,unsigned method,Float *r) {
    if(!a.m || a.e>=7) { *r=a;return F_OK; }
    unsigned fracbits=(unsigned)(7-a.e);
    unsigned q=0,remainder=a.m,den=512;
    if(fracbits<=8) {
        den=1u<<fracbits;q=a.m/den;remainder=a.m%den;
    }
    if(method==12 && !a.neg && remainder) ++q;
    if(method==14 && a.neg && remainder) ++q;
    if(method==16 && (remainder*2>den || (remainder*2==den && (q&1)))) ++q;
    return norm(q,1,0,a.neg,r);
}
/* Match UA1 generic typed shape checks before method-specific type checks. */
static unsigned field(const uint8_t *p,size_t n,size_t *z) {
    if(!n)return F_INVALID;
    size_t k;
    switch(p[0]){
      case 1:case 7:case 8:case 0x30:k=2;break;
      case 2:case 3:case 4:k=3;break;
      case 5:case 6:k=5;break;
      case 9:k=6;break;
      case 0x11:case 0x12:case 0x13:case 0x14:
        if(n<2)return F_INVALID;
        k=2+(size_t)p[1]*(p[0]==0x11?1:p[0]==0x14?4:2);break;
      case 0x15:case 0x16:
        if(n<3)return F_INVALID;
        k=3+(size_t)p[1]*p[2]*(p[0]==0x15?1:2);break;
      case 0x20:case 0x21:{
        const uint8_t *last=memchr(p+1,10,n-1);
        if(!last)return F_INVALID;
        k=(size_t)(last-p)+1;break;
      }
      default:return F_TYPE;
    }
    if(k>n)return F_INVALID;
    *z=k;return F_OK;
}
static unsigned output(const uint8_t *result,size_t len,uint8_t **out,size_t *z) {
    uint8_t *p=malloc(len);
    if(!p)return F_BACKEND;
    memcpy(p,result,len);
    *out=p;*z=len;
    return F_OK;
}
unsigned ua_float(uint16_t service,uint16_t method,const uint8_t *p,size_t n,
                  uint8_t **out,size_t *z) {
    *out=NULL;*z=0;
    uint8_t answer[6];
    Float a,b,r;
    if(service==8 && method==2) {
        if(n!=3)return F_INVALID;
        if(p[0]!=4)return F_TYPE;
        if(!decode(p+1,&a))return F_INVALID;
        if(square_root(a,&r)!=F_OK)return F_ARITH;
        encode(answer,r);
        if(multiply(r,r,&b)!=F_OK)return F_ARITH;
        encode(answer+3,b);
        return output(answer,6,out,z);
    }
    if(service!=1 || method<5 || method>19 || method==10)return F_UNKNOWN;
    size_t first=0,second=0;
    unsigned err=field(p,n,&first);
    if(err)return err;
    if(method<=9) {
        err=field(p+first,n-first,&second);
        if(err)return err;
    }
    if(n!=first+second)return F_INVALID;
    if(method==13) {
        /* Canonical bit patterns produced by the rconst Cao table. */
        static const uint8_t constants[5][3]={{4,0xc9,0x41},{4,0xae,0x41},
           {4,0xb5,0x40},{4,0xb1,0x3f},{4,0xcf,0x40}};
        if(p[0]!=1)return F_TYPE;
        if(!p[1] || p[1]>5)return F_RANGE;
        return output(constants[p[1]-1],3,out,z);
    }
    if(p[0]!=4 || (second && p[first]!=4))return F_TYPE;
    if(!decode(p+1,&a) || (second && !decode(p+first+1,&b)))return F_INVALID;
    switch(method) {
      case 5:case 8:case 9:
        err=ua_f16_binary(method==5?1:method==8?2:3,p+1,p+first+1,answer+1);
        answer[0]=4;
        return err?err:output(answer,3,out,z);
      case 6:answer[0]=7;answer[1]=(uint8_t)cmp(a,b);return output(answer,2,out,z);
      case 7:if(!b.m)return F_ARITH;
             err=norm(a.m,b.m,a.e-b.e,a.neg^b.neg,&r);break;
      case 11:r=a;r.neg=0;break;
      case 12:case 14:case 16:case 19:err=integer_round(a,method,&r);break;
      case 15:r=a;if(r.m)r.neg^=1;break;
      case 17:r=a.m?(Float){128,0,a.neg}:zero_value;break;
      case 18:err=square_root(a,&r);break;
      default:return F_UNKNOWN;
    }
    if(err)return err;
    encode(answer,r);
    return output(answer,3,out,z);
}
