// SPDX-License-Identifier: MIT
#include "cao-native.h"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks;
static uint32_t rng=0x1357abdfu;
static uint32_t next(void){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
static size_t t(uint8_t *p,unsigned type,unsigned r,const unsigned *dims,const int *a){
    size_t n=1,k=3;
    p[0]=0x17;p[1]=(uint8_t)type;p[2]=(uint8_t)r;
    for(unsigned i=0;i<r;++i){
        unsigned d=dims[i];p[k++]=(uint8_t)d;p[k++]=(uint8_t)(d>>8);n*=d;
    }
    for(size_t i=0;i<n;++i){unsigned d=(uint16_t)a[i];p[k++]=(uint8_t)d;p[k++]=(uint8_t)(d>>8);}
    return k;
}
static void test(cao_native *s,unsigned service,unsigned method,const uint8_t *a,size_t n,
                 unsigned expected_status,const uint8_t *want,size_t size){
    uint8_t result[4120];size_t out_size=size?size:sizeof result;
    uint16_t status=0xfefe;memset(result,0xa5,sizeof result);
    assert(!cao_native_try_call(s,"cao-unified",(uint16_t)service,(uint16_t)method,a,n,
                                result,out_size,-1,&status));
    if(status!=expected_status){
        fprintf(stderr,"route %u/%u case %u got status %u, expected %u\n",service,method,checks,status,expected_status);
        abort();
    }
    if(status)for(size_t i=0;i<sizeof result;++i)assert(result[i]==0xa5);
    else{assert(!memcmp(result,want,size));for(size_t i=size;i<sizeof result;++i)assert(result[i]==0xa5);}
    ++checks;
}
static size_t points(uint8_t *req,unsigned dim,unsigned n,const int *p){
    size_t size=0;for(unsigned i=0;i<n;++i)size+=t(req+size,3,1,&dim,p+i*dim);return size;
}
static unsigned order(int64_t x){return (uint8_t)((x>0)-(x<0));}
int main(void){
    cao_native *s=cao_native_open();assert(s);
    assert(!cao_native_require(s,"cao-unified","0.4.0"));
    uint8_t x[8300],y[4120];
    size_t n,k;
    const unsigned a2[]={2,3}, b2[]={3,2}, c2[]={2,2}, d2[]={2,2,2};
    const int a[]={1,2,3,4,5,6},b[]={7,8,9,10,11,12};
    n=t(x,3,2,a2,a);n+=t(x+n,3,2,b2,b);
    memcpy(x+n,(uint8_t[]){1,1,1,0},4);n+=4;
    k=t(y,3,2,c2,(int[]){58,64,139,154});test(s,10,7,x,n,0,y,k);
    x[n-1]=1;test(s,10,7,x,n,3,NULL,0);x[n-1]=0;test(s,10,7,x,n-1,2,NULL,0);

    n=t(x,3,3,d2,(int[]){0,1,2,3,4,5,6,7});
    memcpy(x+n,(uint8_t[]){0x11,3,2,0,1},5);
    k=t(y,3,3,d2,(int[]){0,2,4,6,1,3,5,7});test(s,10,5,x,n+5,0,y,k);
    x[n+4]=0;test(s,10,5,x,n+5,3,NULL,0);
    memcpy(x+n,(uint8_t[]){0x12,2,4,0,2,0},6);
    k=t(y,3,2,(unsigned[]){4,2},(int[]){0,1,2,3,4,5,6,7});test(s,10,4,x,n+6,0,y,k);
    x[n+2]=3;test(s,10,4,x,n+6,3,NULL,0);
    memcpy(x+n,(uint8_t[]){1,1},2);
    k=t(y,3,2,c2,(int[]){2,4,10,12});test(s,10,6,x,n+2,0,y,k);

    const unsigned v2[]={2};
    n=t(x,3,1,v2,(int[]){32767,-32768});n+=t(x+n,3,1,v2,(int[]){1,-1});
    test(s,10,1,x,n,6,NULL,0);
    test(s,10,2,x,n,6,NULL,0);
    k=t(y,3,1,v2,(int[]){32766,-32767});test(s,10,3,x,n,0,y,k);
    x[n/2+1]=4;test(s,10,1,x,n,2,NULL,0);
    x[n/2+1]=3;test(s,10,1,x,n+1,2,NULL,0);
    x[0]=0x15;test(s,10,1,x,n,5,NULL,0);
    const int f1=0x4080,f2=0x4180,f3=0x41c0,f4=0x4280,f6=0x42c0;
    n=t(x,4,1,v2,(int[]){f1,f2});n+=t(x+n,4,1,v2,(int[]){f2,f4});
    k=t(y,4,1,v2,(int[]){f3,f6});test(s,10,1,x,n,0,y,k);
    k=t(y,4,1,v2,(int[]){f2,0x4380});test(s,10,2,x,n,0,y,k);
    n=t(x,4,1,v2,(int[]){f1,f2});x[n]=1;x[n+1]=0;
    test(s,10,6,x,n+2,0,(uint8_t[]){4,0xc0,0x41},3);
    /* Check canonical encoding and exponent underflow / overflow. */
    x[5]=0x01;test(s,10,6,x,n+2,2,NULL,0);
    n=t(x,4,1,(unsigned[]){1},(int[]){0x7fff});
    n+=t(x+n,4,1,(unsigned[]){1},(int[]){f2});
    test(s,10,2,x,n,6,NULL,0);
    n=t(x,4,1,(unsigned[]){1},(int[]){0x0180});
    n+=t(x+n,4,1,(unsigned[]){1},(int[]){0x3f80});
    test(s,10,2,x,n,6,NULL,0);

    /* Accumulation may cancel terms even when a single product exceeds i16. */
    n=t(x,3,1,v2,(int[]){32767,32767});n+=t(x+n,3,1,v2,(int[]){32767,-32767});
    memcpy(x+n,(uint8_t[]){1,0,1,0},4);
    test(s,10,7,x,n+4,0,(uint8_t[]){3,0,0},3);

    int large[2048]={0};large[2047]=-11;
    n=t(x,3,1,(unsigned[]){2048},large);x[n]=1;x[n+1]=0;
    test(s,10,6,x,n+2,0,(uint8_t[]){3,245,255},3);
    x[3]=1;test(s,10,6,x,n+2,8,NULL,0);x[3]=0;x[4]=0;
    test(s,10,6,x,n+2,3,NULL,0);
    x[2]=0;test(s,10,6,x,n+2,3,NULL,0);

    n=points(x,2,3,(int[]){-32768,-32768,32767,-32768,-32768,32767});
    test(s,11,1,x,n,0,(uint8_t[]){7,1},2);
    n=points(x,3,4,(int[]){-32768,-32768,-32768,32767,-32768,-32768,-32768,32767,-32768,-32768,-32768,32767});
    test(s,11,2,x,n,0,(uint8_t[]){7,1},2);
    n=points(x,3,4,(int[]){0,0,0,1,0,0,0,1,0,-2,1,-1});
    test(s,11,2,x,n,0,(uint8_t[]){7,255},2);
    n=points(x,3,4,(int[]){0,0,0,1,0,0,0,1,0,-2,1,0});
    test(s,11,2,x,n,0,(uint8_t[]){7,0},2);

    const int seg[][9]={
      {0,0,3,3,0,3,3,0,1},{0,0,3,3,3,3,4,4,1},{0,0,3,0,2,0,4,0,1},
      {0,0,3,0,4,0,5,0,0},{2,0,2,0,0,0,3,0,1},{2,1,2,1,0,0,3,0,0},
      {2,1,2,1,2,1,2,1,1},{2,1,2,1,2,2,2,2,0}};
    for(unsigned i=0;i<sizeof(seg)/sizeof(seg[0]);++i){
        n=points(x,2,4,seg[i]);test(s,11,3,x,n,0,(uint8_t[]){8,(uint8_t)seg[i][8]},2);
    }
    n=points(x,2,4,(int[]){0,0,4,0,0,4,2,2});test(s,11,4,x,n,0,(uint8_t[]){8,1},2);
    n=points(x,2,4,(int[]){0,4,4,0,0,0,1,1});test(s,11,4,x,n,0,(uint8_t[]){8,1},2);
    n=points(x,2,4,(int[]){0,0,4,0,0,4,3,3});test(s,11,4,x,n,0,(uint8_t[]){8,0},2);
    n=points(x,2,4,(int[]){0,0,4,0,3,0,3,3});test(s,11,4,x,n,3,NULL,0);
    n=t(x,3,2,a2,(int[]){2,0,4,0,3,-1});n+=t(x+n,3,1,v2,(int[]){2,3});
    k=t(y,3,1,v2,(int[]){8,8});test(s,11,5,x,n,0,y,k);
    n=t(x,4,2,a2,(int[]){f2,0,f4,0,f2,f1});n+=t(x+n,4,1,v2,(int[]){f1,f2});
    k=t(y,4,1,v2,(int[]){f6,0x42a0});test(s,11,5,x,n,0,y,k);

    for(unsigned i=0;i<250;++i){
        unsigned m=1+next()%4,d=1+next()%4,z=1+next()%4;
        int lhs[16],rhs[16],ref[16];
        for(unsigned j=0;j<m*d;++j)lhs[j]=(int)(next()%31)-15;
        for(unsigned j=0;j<d*z;++j)rhs[j]=(int)(next()%31)-15;
        for(unsigned j=0;j<m;++j)for(unsigned k0=0;k0<z;++k0){
            int v=0;for(unsigned l=0;l<d;++l)v+=lhs[j*d+l]*rhs[l*z+k0];
            ref[j*z+k0]=v;
        }
        n=t(x,3,2,(unsigned[]){m,d},lhs);n+=t(x+n,3,2,(unsigned[]){d,z},rhs);
        memcpy(x+n,(uint8_t[]){1,1,1,0},4);
        k=t(y,3,2,(unsigned[]){m,z},ref);test(s,10,7,x,n+4,0,y,k);
        int p[6];for(unsigned j=0;j<6;++j)p[j]=(int)(next()%65536)-32768;
        int64_t area=(int64_t)p[0]*(p[3]-p[5])+(int64_t)p[2]*(p[5]-p[1])+(int64_t)p[4]*(p[1]-p[3]);
        n=points(x,2,3,p);test(s,11,1,x,n,0,(uint8_t[]){7,(uint8_t)order(area)},2);
    }
    test(s,10,99,NULL,0,1,NULL,0);
    const uint8_t test_case[]={0x17,3,1,1,0,2,0,1,0};
    test(s,10,6,test_case,sizeof test_case,0xff02,NULL,0);
    printf("%u tensor/geometry ABI checks passed\n",checks);
    cao_native_close(s);return 0;
}
