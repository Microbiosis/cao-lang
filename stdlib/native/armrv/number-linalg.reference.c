/* SPDX-License-Identifier: MIT
 * Freestanding readable reference for the target-native number object.
 * Service 1 methods 4/10/34/35/36/37/38/42/43/44/45/46/47; byte contract per SPEC.md.
 * Returns low32 status, high32 output length; errors preserve output.
 */
typedef unsigned char B;
typedef unsigned U;
typedef unsigned long long Q;
typedef long long I64;
static inline void put16(B *p,U v){p[0]=(B)v;p[1]=(B)(v>>8);}
static inline void put32(B *p,U v){put16(p,v);put16(p+2,v>>16);}
static inline U get16(const B *p){return (U)p[0]|((U)p[1]<<8);}
static inline int signed16(U v){return (int)(v&32767)-(int)(v&32768);}
static inline I64 matrix_element(const B *p,U tag,U i){
    if(tag==0x15)return p[i];
    U v=get16(p+2*i);
    return tag==0x18?signed16(v):(int)v;
}
Q cao_number_linalg(U method,const B *in,U len,B *out,U cap){
    B result[131];
    U size=0;
    if(method!=4&&method!=10&&(method<34||method>38)&&(method<42||method>47))return 1;
    if(!in)return 2;
    if(method==10||method==37||method==38||method>=42){
        if(len<3)return 2;
        U tag=in[0],m=in[1],k=in[2];
        if(tag!=0x15&&tag!=0x16&&tag!=0x18)return 5;
        if(!m||!k||m>8||k>8||((method==38||method==45)&&m!=k)||(method==38&&m>3))return 3;
        U w=tag==0x15?1:2,off=3+w*m*k;
        if(method==37||method==38||method==45){
            if(len!=off)return 2;
            if(method==37){
                result[0]=(B)tag;result[1]=(B)k;result[2]=(B)m;size=len;
                for(U i=0;i<m;i++)for(U j=0;j<k;j++)for(U l=0;l<w;l++)
                    result[3+w*(j*m+i)+l]=in[3+w*(i*k+j)+l];
            }else if(method==45){
                I64 v=0;
                for(U i=0;i<m;i++)v+=matrix_element(in+3,tag,i*(m+1));
                result[0]=0x0a;put32(result+1,(U)(Q)v);put32(result+5,(U)((Q)v>>32));size=9;
            }else{
                /* Exact for <=3x3 matrices. */
                I64 a[9],v=0;
                for(U i=0;i<m*k;i++)a[i]=matrix_element(in+3,tag,i);
                if(m==1)v=a[0];
                else if(m==2)v=a[0]*a[3]-a[1]*a[2];
                else v=a[0]*(a[4]*a[8]-a[5]*a[7])-a[1]*(a[3]*a[8]-a[5]*a[6])+a[2]*(a[3]*a[7]-a[4]*a[6]);
                result[0]=0x0a;put32(result+1,(U)(Q)v);put32(result+5,(U)((Q)v>>32));size=9;
            }
        }else{
            /* Matrix-vector product shares the exact matrix row reduction:
               only the second input and result record headers differ. */
            U vector=method==47,header=vector?2:3;
            if(len<off+header)return 2;
            U rhs_tag=vector?(tag==0x18?0x13:tag-4):tag;
            if(in[off]!=rhs_tag)return 5;
            U r=in[off+1],n=vector?1:in[off+2];
            if(!n||n>8||((method==10||vector)?r!=k:(r!=m||n!=k)))return 3;
            if(len!=off+header+w*r*n)return 2;
            const B *a=in+3,*b=in+off+header;
            if(method==46){
                /* Frobenius inner product is a single flat exact reduction.
                   The common validated tag selects decoding once, not once
                   per operand/element; no intermediate matrix or range test. */
                I64 dot=0;
                U count=m*k;
                if(tag==0x15){
                    for(U i=0;i<count;i++)dot+=(I64)a[i]*b[i];
                }else if(tag==0x16){
                    for(U i=0;i<count;i++,a+=2,b+=2)dot+=(I64)get16(a)*get16(b);
                }else{
                    for(U i=0;i<count;i++,a+=2,b+=2)dot+=(I64)signed16(get16(a))*signed16(get16(b));
                }
                result[0]=0x0a;put32(result+1,(U)(Q)dot);put32(result+5,(U)((Q)dot>>32));size=9;
            }else{
                U ot=tag==0x18||(tag==0x15&&method==43)?0x18:0x16;
                result[0]=(B)(vector?(ot==0x18?0x13:0x12):ot);result[1]=(B)m;result[2]=(B)n;size=header+2*m*n;
                /* Reuse decoded right-hand columns and each decoded left row
                   when a product has enough work to amortize the staging cost.
                   Keep the small-product path and all wire/error semantics. */
                U product=method==10||vector, staged=product&&m*n*k>=32;
                int columns[64], row[8];
                if(staged)for(U j=0;j<n;j++)for(U l=0;l<k;l++)
                    columns[j*k+l]=(int)matrix_element(b,tag,l*n+j);
                for(U i=0;i<m;i++){
                  if(staged)for(U l=0;l<k;l++)row[l]=(int)matrix_element(a,tag,i*k+l);
                  for(U j=0;j<n;j++){
                    I64 v=0;
                    if(product){
                        if(staged){
                            for(U l=0;l<k;l++)v+=(I64)row[l]*columns[j*k+l];
                        }else{
                            for(U l=0;l<k;l++)v+=matrix_element(a,tag,i*k+l)*matrix_element(b,tag,l*n+j);
                        }
                    }else{
                        v=matrix_element(a,tag,i*n+j);
                        I64 y=matrix_element(b,tag,i*n+j);
                        v=method==42?v+y:method==43?v-y:v*y;
                    }
                    if(ot==0x18?(v<-32768||v>32767):(v<0||v>65535))return 6;
                    put16(result+header+2*(i*n+j),(U)v);
                  }
                }
            }
        }
    }else{
        if(len<2)return 2;
        U tag=in[0];
        if(tag!=0x11&&tag!=0x12&&tag!=0x13)return 5;
        U width=tag==0x11?1:2,mt=tag==0x13?0x18:tag+4;
        U n=in[1],off=2+width*n;
        if(!n||n>8||(method==4&&n!=3))return 3;
        if(len<off+2)return 2;
        if(in[off]!=tag)return 5;
        if(in[off+1]!=n)return 3;
        if(len!=off+2+width*n)return 2;
        const B *a=in+2,*b=in+off+2;
        if(method==35){
            I64 sum=0;
            for(U i=0;i<n;i++)sum+=matrix_element(a,mt,i)*matrix_element(b,mt,i);
            if(tag==0x13?(sum<-32768||sum>32767):(sum<0||sum>65535))return 6;
            result[0]=(B)(tag==0x13?3:2);put16(result+1,(U)sum);size=3;
        }else if(method==4){
            result[0]=0x14;result[1]=3;size=14;
            for(U i=0;i<3;i++){
                U j=(i+1)%3,k=(i+2)%3;
                I64 v=matrix_element(a,mt,j)*matrix_element(b,mt,k)-matrix_element(a,mt,k)*matrix_element(b,mt,j);
                if(v<(-2147483647ll-1)||v>2147483647ll)return 6;
                put32(result+2+4*i,(U)v);
            }
        }else{
            U ow=tag==0x11?2:4;
            result[0]=(B)(tag==0x11?(method==34?0x12:0x13):0x14);result[1]=(B)n;size=2+ow*n;
            for(U i=0;i<n;i++){
                I64 x=matrix_element(a,mt,i),y=matrix_element(b,mt,i);
                U v=(U)(method==34?x+y:x-y);
                if(ow==2)put16(result+2+ow*i,v);else put32(result+2+ow*i,v);
            }
        }
    }
    if(cap<size)return 8;
    if(!out)return 2;
    for(U i=0;i<size;i++)out[i]=result[i];
    return (Q)size<<32;
}
