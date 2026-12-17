// SPDX-License-Identifier: MIT
// Optional development oracle; the installed PE is rebuilt by Cao.
#define CAO_WIN_STDLIB
#include "win64-coff-lock.reference.c"
static B *copy_bytes(B *d,const void *s,U n) {
 const B *b=s; for(U i=0;i<n;++i)d[i]=b[i]; return d+n;
}
static void put(B *p,U u) {for(U i=0;i<4;++i)p[i]=(B)(u>>(i*8));}
U author_cwa1(const B *p,U n,B *dst) {
 static const char abi[]="CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n";
 static const char bind[]="CAO-SOURCE-BIND 1 ";
 static const char routes[]="\nimport cao-unified 0.4.0\nimport cao-winpair 1.0.0\nbind number.uadd -\nbind winpair.sum -\n";
 static const char abi_lock[]="CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t";
 static const char obj_lock[]="CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t";
 enum { A=sizeof(abi)-1, D=sizeof(bind)-1+64+sizeof(routes)-1,
        L=sizeof(abi_lock)-1+65, O=sizeof(obj_lock)-1+130 };
 if(n<13||n>1048576||le(p)!=0x31415743u||le(p+8)!=A)return 0;
 U s=le(p+4);
 if(!s||s>4096||s+A>=n-12)return 0;
 U objn=n-12-s-A, total=24+s+D+A+L+O+objn;
 if(total>1048576)return 0;
 const B *q=p+12+s;U m=A;if(!token(&q,&m,abi,A))return 0;
 B sh[64],ah[64],oh[64];
 hexsha(p+12,s,sh);hexsha(p+12+s,A,ah);hexsha(q,objn,oh);
 put(dst,0x33425743u);put(dst+4,s);put(dst+8,D);put(dst+12,A);put(dst+16,L);put(dst+20,O);
 B *w=copy_bytes(dst+24,p+12,s);
 w=copy_bytes(w,bind,sizeof(bind)-1);w=copy_bytes(w,sh,64);w=copy_bytes(w,routes,sizeof(routes)-1);
 w=copy_bytes(w,abi,A);w=copy_bytes(w,abi_lock,sizeof(abi_lock)-1);w=copy_bytes(w,ah,64);*w++='\n';
 w=copy_bytes(w,obj_lock,sizeof(obj_lock)-1);w=copy_bytes(w,ah,64);*w++='\t';w=copy_bytes(w,oh,64);*w++='\n';
 copy_bytes(w,q,objn);return total;
}
