// SPDX-License-Identifier: MIT
// Shared development reference for the Linux x64/ARM64/RISC-V64 Cao
// byte emitters. Runtime has no libc, child processes or external tools.
#if !defined(__x86_64__) && !defined(__aarch64__) && !defined(__riscv)
#error "requires Linux x86-64, AArch64 or RISC-V"
#endif
typedef unsigned long Size;
#if defined(__x86_64__)
enum { NR_READ=0, NR_WRITE=1, NR_MMAP=9, NR_MREMAP=25 };
#else
enum { NR_READ=63, NR_WRITE=64, NR_MMAP=222, NR_MREMAP=216 };
#endif
static long syscall6(long n, long a, long b, long c, long d, long e, long f) {
#if defined(__x86_64__)
    register long r10 __asm__("r10")=d,r8 __asm__("r8")=e,r9 __asm__("r9")=f;
    __asm__ volatile("syscall":"+a"(n):"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory","cc");
    return n;
#elif defined(__aarch64__)
    register long nr __asm__("x8")=n,r0 __asm__("x0")=a,r1 __asm__("x1")=b,r2 __asm__("x2")=c,
        r3 __asm__("x3")=d,r4 __asm__("x4")=e,r5 __asm__("x5")=f;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory","cc");
    return r0;
#else
    register long nr __asm__("a7")=n,r0 __asm__("a0")=a,r1 __asm__("a1")=b,r2 __asm__("a2")=c,
        r3 __asm__("a3")=d,r4 __asm__("a4")=e,r5 __asm__("a5")=f;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory");
    return r0;
#endif
}
static void *allocate(Size bytes) {
    if(!bytes||bytes>(~0UL>>1))return 0;
    long p=syscall6(NR_MMAP,0,(long)bytes,3,0x22,-1,0);
    return p<0?0:(void*)p;
}
static int mul(Size a,Size b,Size *r){if(a&&b>~0UL/a)return 0;*r=a*b;return 1;}
static int add(Size a,Size b,Size *r){if(a>~0UL-b)return 0;*r=a+b;return 1;}
static unsigned char *output,*out;
struct Seen {char *name,*version,*path;};
static struct Seen *seen;
static Size *identities,*paths,slots,capacity;
static Size hash(Size h,const char *s){while(*s){h^=(unsigned char)*s++;h*=1099511628211UL;}return h;}
static Size identity_hash(const char *name,const char *version){
    Size h=hash(14695981039346656037UL,name);
    return hash((h^'\t')*1099511628211UL,version);
}
static int eq(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static int digit(char c){return c>='0'&&c<='9';}
static int lower(char c){return c>='a'&&c<='z';}
static int allowed(char c){return digit(c)||lower(c)||(c>='A'&&c<='Z')||c=='-';}
static int component(const char *s,Size n){
    if(!n||n>64||!lower(s[0]))return 0;
    if(n==3&&((s[0]=='c'&&s[1]=='o'&&s[2]=='n')||(s[0]=='p'&&s[1]=='r'&&s[2]=='n')||
             (s[0]=='a'&&s[1]=='u'&&s[2]=='x')||(s[0]=='n'&&s[1]=='u'&&s[2]=='l')))return 0;
    if(n==4&&digit(s[3])&&((s[0]=='c'&&s[1]=='o'&&s[2]=='m')||
                         (s[0]=='l'&&s[1]=='p'&&s[2]=='t')))return 0;
    for(unsigned i=1;i<n;i++)if(!lower(s[i])&&!digit(s[i])&&s[i]!='-')return 0;
    return 1;
}
static Size len(const char *s){Size n=0;while(s[n])n++;return n;}
static int path_ok(const char *p){
    if(len(p)>192)return 0;
    for(;;){const char *s=p;while(*p&&*p!='/')p++;
        if(!component(s,p-s))return 0;
        if(!*p)return 1;
        p++;
    }
}
static int tag(const char **next,int pre){
    const char *s=*next;
    for(;;){
        const char *begin=s;int numeric=1;
        while(allowed(*s)){numeric&=digit(*s);s++;}
        if(s==begin||(pre&&numeric&&s-begin>1&&*begin=='0'))return 0;
        if(*s!='.')break;
        s++;
    }
    *next=s;return 1;
}
struct version { unsigned long part[3]; unsigned pre,build; };
static int version(const char *start,struct version *v){
    const char *s=start;
    if(len(s)>64)return 0;
    for(unsigned i=0;i<3;i++){
        unsigned long n=0;
        if(!digit(*s)||(*s=='0'&&digit(s[1])))return 0;
        do{unsigned d=*s++-'0';if(n>(~0UL-d)/10)return 0;n=n*10+d;}while(digit(*s));
        v->part[i]=n;
        if(i<2&&*s++!='.')return 0;
    }
    v->pre=0;v->build=0;
    if(*s=='-'){v->pre=++s-start;if(!tag(&s,1))return 0;}
    if(*s=='+'){v->build=++s-start;if(!tag(&s,0))return 0;}
    return !*s;
}
static void typed(const struct version *v){
    for(unsigned i=0;i<3;i++)for(unsigned j=0;j<8;j++)*out++=v->part[i]>>(8*j);
    *out++=v->pre;*out++=v->build;
}
static void string(const char *s){while((*out++=*s++)){}}
static char *row(char **p){
    char *s=*p,*t=s;while(*t&&*t!='\n')t++;
    if(!*t)return 0;
    *t=0;*p=t+1;return s;
}
static int insert(char *name,char *ver,char *path,Size n){
    Size id=identity_hash(name,ver)&(slots-1),p=hash(14695981039346656037UL,path)&(slots-1);
    while(identities[id]){
        struct Seen *v=&seen[identities[id]-1];
        if(eq(name,v->name)&&eq(ver,v->version))return 0;
        id=(id+1)&(slots-1);
    }
    while(paths[p]){
        struct Seen *v=&seen[paths[p]-1];
        if(eq(path,v->path))return 0;
        p=(p+1)&(slots-1);
    }
    seen[n].name=name;seen[n].version=ver;seen[n].path=path;
    identities[id]=n+1;paths[p]=n+1;
    return 1;
}
static int registry(char *p){
    Size n=0;
    while(*p){
        if(n==capacity)return 0;
        char *q=row(&p),*f[4];struct version v;
        if(!q)return 0;
        for(unsigned i=0;i<4;i++){
            f[i]=q;while(*q&&*q!='\t')q++;
            if(i<3){if(!*q)return 0;*q++=0;}
        }
        if(*q||!eq(f[0],"package")||!component(f[1],len(f[1]))||
           !version(f[2],&v)||!path_ok(f[3])||!insert(f[1],f[2],f[3],n))return 0;
        n++;
        string(f[1]);string(f[2]);string(f[3]);typed(&v);
    }
    *out++=0xa9;return n==capacity;
}
static int constraints(char *p){
    for(unsigned n=0;*p;n++){
        char *s=row(&p);struct version v;
        if(!s||n==128)return 0;
        unsigned mode=*s=='^'?1:*s=='~'?2:0;
        if(!version(s+(mode!=0),&v)||(mode&&(v.pre||v.build)))return 0;
        *out++=mode;typed(&v);
    }
    *out++=0xaa;return 1;
}
__attribute__((used,noinline)) static long entry(void){
    Size n=0,allocated=4096;
    char *input=allocate(allocated);
    if(!input)return 1;
    for(;;){
        // Maintain one byte for the parser's terminator; grow only when actual
        // incoming bytes require it. mremap preserves the original snapshot.
        if(n==allocated-1){
            Size next;if(!mul(allocated,2,&next)||next>(~0UL>>1))return 1;
            long v=syscall6(NR_MREMAP,(long)input,(long)allocated,(long)next,1,0,0);
            if(v<0)return 1;
            input=(char*)v;allocated=next;
        }
        long k=syscall6(NR_READ,0,(long)(input+n),(long)(allocated-1-n),0,0,0);
        if(k==-4)continue;
        if(k<0)return 1;
        if(!k)break;
        n+=(Size)k;
    }
    if(!n||input[n-1]!='\n')return 1;
    Size lines=0;
    for(Size i=0;i<n;i++){if(!input[i])return 1;lines+=input[i]=='\n';}
    input[n]=0;
    char *p=input,*head=row(&p);
    if(!head)return 1;
    capacity=lines-1;
    Size bytes,extra;
    if(!mul(capacity,26,&extra)||!add(n,extra,&bytes)||!add(bytes,1,&bytes))return 1;
    output=allocate(bytes);out=output;if(!output)return 1;
    if(eq(head,"CAO-REGISTRY\t1")){
        if(capacity){
            Size wanted;
            if(!mul(capacity,2,&wanted)||!mul(capacity,sizeof(*seen),&bytes))return 1;
            seen=allocate(bytes);if(!seen)return 1;
            slots=1;
            while(slots<wanted){if(!mul(slots,2,&slots))return 1;}
            if(!mul(slots,sizeof(*identities),&bytes))return 1;
            identities=allocate(bytes);paths=allocate(bytes);
            if(!identities||!paths)return 1;
        }
        if(!registry(p))return 1;
    }else if(!eq(head,"CAC1")||!constraints(p))return 1;
    unsigned char *s=output;
    while(s<out){
        long k=syscall6(NR_WRITE,1,(long)s,(long)(out-s),0,0,0);
        if(k==-4)continue;
        if(k<=0)return 1;
        s+=k;
    }
    return 0;
}
#if defined(__x86_64__)
__asm__(".text\n.globl _start\n_start:\ncall entry\nmov %rax,%rdi\nmov $60,%rax\nsyscall\n");
#elif defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nbl entry\nmov x8,#93\nsvc #0\n");
#else
__asm__(".text\n.globl _start\n_start:\ncall entry\nli a7,93\necall\n");
#endif
