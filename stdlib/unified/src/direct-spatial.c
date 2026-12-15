/* Dense tensor and geometric predicates on Cao's existing numeric values. */
#include "ua-direct.h"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { OK, UNKNOWN, INVALID, RANGE, STATE, TYPE, ARITH, BACKEND, LIMIT };
enum { I16=3, F16=4, ORDER=7, BOOL=8, VU8=0x11, VU16=0x12,
       TENSOR=0x17, MAX_RANK=4, MAX_CELLS=2048 };
typedef struct {
    unsigned type, rank, dim[MAX_RANK];
    size_t stride[MAX_RANK], count;
    const uint8_t *value;
} Tensor;
typedef struct { const uint8_t *p; size_t n; } Input;

static unsigned extent(Tensor *t) {
    size_t k=1;
    if(!t->rank||t->rank>MAX_RANK)return RANGE;
    for(unsigned i=t->rank;i-->0;){
        if(!t->dim[i])return RANGE;
        if(t->dim[i]>MAX_CELLS/k)return LIMIT;
        t->stride[i]=k;k*=t->dim[i];
    }
    t->count=k;return OK;
}
static unsigned tensor(Input *in,Tensor *t) {
    if(in->n<3)return INVALID;
    if(in->p[0]!=TENSOR||(in->p[1]!=I16&&in->p[1]!=F16))return TYPE;
    *t=(Tensor){.type=in->p[1],.rank=in->p[2]};
    if(!t->rank||t->rank>MAX_RANK)return RANGE;
    size_t h=3u+2u*t->rank;
    if(in->n<h)return INVALID;
    for(unsigned i=0;i<t->rank;++i)t->dim[i]=ua_get16(in->p+3+2u*i);
    unsigned err=extent(t);if(err)return err;
    size_t n=h+2*t->count;
    if(n>in->n)return INVALID;
    t->value=in->p+h;
    if(t->type==F16)for(size_t i=0;i<t->count;++i)
        if(!ua_f16_valid(t->value+2*i))return INVALID;
    in->p+=n;in->n-=n;
    return OK;
}
static unsigned axis(Input *in,unsigned rank,unsigned *v) {
    if(in->n<2)return INVALID;
    if(in->p[0]!=1)return TYPE;
    *v=in->p[1];in->p+=2;in->n-=2;
    return *v<rank?OK:RANGE;
}
static unsigned vector_arg(Input *in,unsigned type,unsigned *v,unsigned *count) {
    if(in->n<2)return INVALID;
    if(in->p[0]!=type)return TYPE;
    *count=in->p[1];
    if(!*count||*count>MAX_RANK)return RANGE;
    size_t n=2u+*count*(type==VU16?2u:1u);
    if(in->n!=n)return INVALID;
    for(unsigned i=0;i<*count;++i)v[i]=type==VU16?ua_get16(in->p+2+2u*i):in->p[2+i];
    in->p+=n;in->n-=n;return OK;
}
static uint8_t *result(const Tensor *t,uint8_t **payload,size_t *len) {
    if(t->rank==0){
        *len=3;uint8_t *r=malloc(3);if(!r)return NULL;
        r[0]=(uint8_t)t->type;*payload=r+1;return r;
    }
    size_t h=3u+2u*t->rank;
    *len=h+2u*t->count;
    uint8_t *r=malloc(*len);if(!r)return NULL;
    r[0]=TENSOR;r[1]=(uint8_t)t->type;r[2]=(uint8_t)t->rank;
    for(unsigned i=0;i<t->rank;++i)ua_put16(r+3+2u*i,(uint16_t)t->dim[i]);
    *payload=r+h;return r;
}
static unsigned publish(uint8_t *p,size_t n,unsigned err,uint8_t **out,size_t *z) {
    if(err){free(p);return err;}
    *out=p;*z=n;return OK;
}
static unsigned small(uint8_t tag,uint8_t value,uint8_t **out,size_t *z) {
    uint8_t *r=malloc(2);if(!r)return BACKEND;
    r[0]=tag;r[1]=value;return publish(r,2,OK,out,z);
}
static unsigned scalar_op(unsigned type,unsigned op,const uint8_t *a,const uint8_t *b,uint8_t *d) {
    return type==I16?ua_i16_binary(op,a,b,d):ua_f16_binary(op,a,b,d);
}
/* int64 accumulation bounds: MAX_CELLS*32768^2 < 2^42.
 * F16 uses the scalar implementation at every step, in increasing index order.
 * NULL B means a sum; an optional bias is added after the inner product. */
static unsigned linear(unsigned t,const uint8_t *a,size_t sa,const uint8_t *b,size_t sb,
                       size_t n,const uint8_t *bias,uint8_t out[2]) {
    if(t==I16){
        int64_t acc=bias?ua_get_i16(bias):0;
        for(size_t i=0;i<n;++i){
            int64_t x=ua_get_i16(a+2*i*sa);
            acc+=b?x*ua_get_i16(b+2*i*sb):x;
        }
        if(acc<-32768||acc>32767)return ARITH;
        ua_put16(out,(uint16_t)acc);return OK;
    }
    uint8_t acc[2]={0}, product[2];
    for(size_t i=0;i<n;++i){
        const uint8_t *v=a+2*i*sa;
        if(b){
            unsigned err=ua_f16_binary(2,v,b+2*i*sb,product);
            if(err)return err;
            v=product;
        }
        unsigned err=ua_f16_binary(1,acc,v,acc);
        if(err)return err;
    }
    if(bias)return ua_f16_binary(1,acc,bias,out);
    memcpy(out,acc,2);return OK;
}
static int equal_shape(const Tensor *a,const Tensor *b) {
    if(a->rank!=b->rank)return 0;
    for(unsigned i=0;i<a->rank;++i)if(a->dim[i]!=b->dim[i])return 0;
    return 1;
}
static unsigned tensor_call(unsigned m,Input in,uint8_t **out,size_t *z) {
    if(m<1||m>7)return UNKNOWN;
    Tensor a,b,shape;
    unsigned err=tensor(&in,&a);
    if(err)return err;
    shape=a;
    if(m<=3||m==7){
        if((err=tensor(&in,&b)))return err;
        if(a.type!=b.type)return TYPE;
        if(m<=3&&!equal_shape(&a,&b))return RANGE;
    }
    unsigned positions[MAX_RANK]={0},count=0,ax=0,bx=0;
    if(m==4||m==5){
        if((err=vector_arg(&in,m==4?VU16:VU8,positions,&count)))return err;
        if(m==4){
            shape.rank=count;
            for(unsigned i=0;i<count;++i)shape.dim[i]=positions[i];
            if((err=extent(&shape)))return err;
            if(shape.count!=a.count)return RANGE;
        }else{
            if(count!=a.rank)return RANGE;
            unsigned seen=0;
            for(unsigned i=0;i<count;++i){
                unsigned j=positions[i];
                if(j>=a.rank || (seen&(1u<<j)))return RANGE;
                seen|=1u<<j;shape.dim[i]=a.dim[j];
            }
            if((err=extent(&shape)))return err;
        }
    }else if(m==6||m==7){
        if((err=axis(&in,a.rank,&ax)))return err;
        if(m==7){
            if((err=axis(&in,b.rank,&bx)))return err;
            if(a.dim[ax]!=b.dim[bx])return RANGE;
        }
        shape.rank=a.rank-1u+(m==7?b.rank-1u:0u);
        if(shape.rank>MAX_RANK)return RANGE;
        unsigned n=0;
        for(unsigned i=0;i<a.rank;++i)if(i!=ax)shape.dim[n++]=a.dim[i];
        if(m==7)for(unsigned i=0;i<b.rank;++i)if(i!=bx)shape.dim[n++]=b.dim[i];
        shape.count=1;
        if(shape.rank&&(err=extent(&shape)))return err;
    }
    if(in.n)return INVALID;
    uint8_t *d;size_t bytes;
    uint8_t *r=result(&shape,&d,&bytes);if(!r)return BACKEND;
    if(m<=3){
        for(size_t i=0;i<shape.count&&!err;++i)err=scalar_op(a.type,m,a.value+2*i,b.value+2*i,d+2*i);
    }else if(m==4)memcpy(d,a.value,2*a.count);
    else if(m==5){
        for(size_t i=0;i<shape.count;++i){
            size_t x=i,j=0;
            for(unsigned k=shape.rank;k-->0;){
                j+=(x%shape.dim[k])*a.stride[positions[k]];x/=shape.dim[k];
            }
            memcpy(d+2*i,a.value+2*j,2);
        }
    }else for(size_t i=0;i<shape.count&&!err;++i){
        size_t x=i,ai=0,bi=0;
        if(m==7)for(unsigned k=b.rank;k-->0;)if(k!=bx){
            bi+=(x%b.dim[k])*b.stride[k];x/=b.dim[k];
        }
        for(unsigned k=a.rank;k-->0;)if(k!=ax){
            ai+=(x%a.dim[k])*a.stride[k];x/=a.dim[k];
        }
        err=linear(a.type,a.value+2*ai,a.stride[ax],m==7?b.value+2*bi:NULL,
                   m==7?b.stride[bx]:0,a.dim[ax],NULL,d+2*i);
    }
    return publish(r,bytes,err,out,z);
}

typedef struct {int64_t d[3];} Point;
static unsigned point(Input *in,unsigned dim,Point *p) {
    Tensor t;unsigned err=tensor(in,&t);
    if(err)return err;
    if(t.type!=I16)return TYPE;
    if(t.rank!=1||t.dim[0]!=dim)return RANGE;
    for(unsigned k=0;k<dim;++k)p->d[k]=ua_get_i16(t.value+2*k);
    return OK;
}
static int sign(int64_t x){return (x>0)-(x<0);}
static int orient2(Point a,Point b,Point c) {
    return sign((b.d[0]-a.d[0])*(c.d[1]-a.d[1])-(b.d[1]-a.d[1])*(c.d[0]-a.d[0]));
}
static int orient3(Point a,Point b,Point c,Point d) {
    /* Signed triple product, with at most six terms <= 65535^3. */
    int64_t x[3],y[3],z[3];
    for(unsigned k=0;k<3;++k){x[k]=b.d[k]-a.d[k];y[k]=c.d[k]-a.d[k];z[k]=d.d[k]-a.d[k];}
    return sign(x[0]*(y[1]*z[2]-y[2]*z[1])+x[1]*(y[2]*z[0]-y[0]*z[2])+x[2]*(y[0]*z[1]-y[1]*z[0]));
}
static int between(int64_t a,int64_t b,int64_t x) {
    return (a<=x&&x<=b)||(b<=x&&x<=a);
}
static int on_segment(Point a,Point b,Point p) {
    return between(a.d[0],b.d[0],p.d[0])&&between(a.d[1],b.d[1],p.d[1]);
}
static unsigned geom_call(unsigned m,Input in,uint8_t **out,size_t *z) {
    if(m<1||m>5)return UNKNOWN;
    if(m==5){
        Tensor a,p;unsigned err=tensor(&in,&a);
        if(!err)err=tensor(&in,&p);
        if(err)return err;
        if(in.n)return INVALID;
        if(a.type!=p.type)return TYPE;
        if(a.rank!=2||a.dim[0]!=2||a.dim[1]!=3||p.rank!=1||p.dim[0]!=2)return RANGE;
        uint8_t *d;size_t bytes;
        uint8_t *r=result(&p,&d,&bytes);if(!r)return BACKEND;
        for(size_t row=0;row<2 && !err;++row){
            const uint8_t *line=a.value+6*row;
            err=linear(p.type,line,1,p.value,1,2,line+4,d+2*row);
        }
        return publish(r,bytes,err,out,z);
    }
    Point p[4]={0};unsigned n=m==1?3:4,dim=m==2?3:2;
    for(unsigned i=0;i<n;++i){unsigned err=point(&in,dim,&p[i]);if(err)return err;}
    if(in.n)return INVALID;
    if(m==1)return small(ORDER,(uint8_t)orient2(p[0],p[1],p[2]),out,z);
    if(m==2)return small(ORDER,(uint8_t)orient3(p[0],p[1],p[2],p[3]),out,z);
    Point a=p[0],b=p[1],c=p[2],d=p[3];
    int abc=orient2(a,b,c),abd=orient2(a,b,d);
    if(m==3){
        int cda=orient2(c,d,a),cdb=orient2(c,d,b);
        int yes=(abc*abd<0&&cda*cdb<0)||(!abc&&on_segment(a,b,c))||
                (!abd&&on_segment(a,b,d))||(!cda&&on_segment(c,d,a))||(!cdb&&on_segment(c,d,b));
        return small(BOOL,(uint8_t)yes,out,z);
    }
    if(!abc)return RANGE;
    int bcd=orient2(b,c,d),cad=orient2(c,a,d);
    return small(BOOL,(uint8_t)(abc*abd>=0&&abc*bcd>=0&&abc*cad>=0),out,z);
}
unsigned ua_spatial(uint16_t service,uint16_t method,const uint8_t *p,size_t n,uint8_t **out,size_t *z) {
    Input in={p,n};
    return service==10?tensor_call(method,in,out,z):service==11?geom_call(method,in,out,z):UNKNOWN;
}
