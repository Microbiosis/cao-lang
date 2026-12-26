/* SPDX-License-Identifier: MIT
 * Freestanding readable reference for the target-native number object.
 * Existing service 1 methods 4/10/34/35/36; byte contract per SPEC.md.
 * Returns low32 status, high32 output length; errors preserve output.
 */
typedef unsigned char B;
typedef unsigned U;
typedef unsigned long long Q;
typedef long long I64;
static inline int get_i16(const B *p){
    U u=(U)p[0]|((U)p[1]<<8);
    return (int)(u&32767)-(int)(u&32768);
}
static inline void put16(B *p,U v){p[0]=(B)v;p[1]=(B)(v>>8);}
static inline void put32(B *p,U v){put16(p,v);put16(p+2,v>>16);}
Q cao_number_linalg(U method,const B *in,U len,B *out,U cap){
    B result[131];
    U size=0;
    if(method!=4&&method!=10&&method!=34&&method!=35&&method!=36)return 1;
    if(!in)return 2;
    if(method==10){
        if(len<3)return 2;
        U tag=in[0];
        if(tag!=0x15&&tag!=0x18)return 5;
        U w=tag==0x18?2:1;
        U m=in[1],k=in[2],off=3+w*m*k;
        if(!m||!k||m>8||k>8)return 3;
        if(len<off+3)return 2;
        if(in[off]!=tag)return 5;
        U k2=in[off+1],n=in[off+2];
        if(!n||n>8||k2!=k)return 3;
        if(len!=off+3+w*k*n)return 2;
        const B *a=in+3,*b=in+off+3;
        result[0]=tag==0x18?0x18:0x16;result[1]=(B)m;result[2]=(B)n;size=3+2*m*n;
        for(U i=0;i<m;i++)for(U j=0;j<n;j++){
            I64 sum=0;
            for(U l=0;l<k;l++){
                U x=i*k+l,y=l*n+j;
                if(w==2)sum+=(I64)get_i16(a+2*x)*get_i16(b+2*y);
                else sum+=(U)a[x]*b[y];
            }
            if(w==2?(sum<-32768||sum>32767):sum>65535)return 6;
            put16(result+3+2*(i*n+j),sum);
        }
    }else{
        if(len<2)return 2;
        U tag=in[0];
        if(tag!=0x11&&tag!=0x13)return 5;
        U width=tag==0x13?2:1;
        U n=in[1],off=2+width*n;
        if(!n||n>8||(method==4&&n!=3))return 3;
        if(len<off+2)return 2;
        if(in[off]!=tag)return 5;
        if(in[off+1]!=n)return 3;
        if(len!=off+2+width*n)return 2;
        const B *a=in+2,*b=in+off+2;
        if(tag==0x13){
            if(method==35){
                I64 sum=0;
                for(U i=0;i<n;i++)sum+=(I64)get_i16(a+2*i)*get_i16(b+2*i);
                if(sum<-32768||sum>32767)return 6;
                result[0]=3;put16(result+1,(U)sum);size=3;
            }else{
                result[0]=0x14;result[1]=(B)n;size=2+4*n;
                if(method==4){
                    int a0=get_i16(a),a1=get_i16(a+2),a2=get_i16(a+4);
                    int b0=get_i16(b),b1=get_i16(b+2),b2=get_i16(b+4);
                    put32(result+2,(U)((I64)a1*b2-(I64)a2*b1));
                    put32(result+6,(U)((I64)a2*b0-(I64)a0*b2));
                    put32(result+10,(U)((I64)a0*b1-(I64)a1*b0));
                }else for(U i=0;i<n;i++){
                    int x=get_i16(a+2*i),y=get_i16(b+2*i);
                    put32(result+2+4*i,(U)(method==34?x+y:x-y));
                }
            }
        }else if(method==4){
            result[0]=0x14;result[1]=3;size=14;
            put32(result+2,(U)((int)a[1]*b[2]-(int)a[2]*b[1]));
            put32(result+6,(U)((int)a[2]*b[0]-(int)a[0]*b[2]));
            put32(result+10,(U)((int)a[0]*b[1]-(int)a[1]*b[0]));
        }else if(method==35){
            U sum=0;
            for(U i=0;i<n;i++)sum+=(U)a[i]*b[i];
            if(sum>65535)return 6;
            result[0]=2;put16(result+1,sum);size=3;
        }else{
            result[0]=(B)(method==34?0x12:0x13);result[1]=(B)n;size=2+2*n;
            for(U i=0;i<n;i++)put16(result+2+2*i,(U)(method==34?(int)a[i]+b[i]:(int)a[i]-b[i]));
        }
    }
    if(cap<size)return 8;
    if(!out)return 2;
    for(U i=0;i<size;i++)out[i]=result[i];
    return (Q)size<<32;
}
