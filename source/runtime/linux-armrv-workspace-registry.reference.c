// SPDX-License-Identifier: MIT
// Development reference for the matching ARM64/RISC-V64 Cao byte emitters.
// Linux generic 64-bit read/write/exit ABI; no libc or child processes.
#if !defined(__aarch64__) && !defined(__riscv)
#error "requires Linux AArch64 or RISC-V"
#endif
static long syscall3(long n, long a, long b, long c) {
#if defined(__aarch64__)
    register long nr __asm__("x8")=n, r0 __asm__("x0")=a, r1 __asm__("x1")=b, r2 __asm__("x2")=c;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2):"memory","cc");
#else
    register long nr __asm__("a7")=n, r0 __asm__("a0")=a, r1 __asm__("a1")=b, r2 __asm__("a2")=c;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2):"memory");
#endif
    return r0;
}
static char input[65537];
static unsigned char output[65537+128*26], *out=output;
static struct {char *name,*version,*path;} seen[128];
static int eq(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static int digit(char c){return c>='0'&&c<='9';}
static int lower(char c){return c>='a'&&c<='z';}
static int allowed(char c){return digit(c)||lower(c)||(c>='A'&&c<='Z')||c=='-';}
static int component(const char *s,unsigned n){
    if(!n||n>64||!lower(s[0]))return 0;
    if(n==3&&((s[0]=='c'&&s[1]=='o'&&s[2]=='n')||(s[0]=='p'&&s[1]=='r'&&s[2]=='n')||
             (s[0]=='a'&&s[1]=='u'&&s[2]=='x')||(s[0]=='n'&&s[1]=='u'&&s[2]=='l')))return 0;
    if(n==4&&digit(s[3])&&((s[0]=='c'&&s[1]=='o'&&s[2]=='m')||
                         (s[0]=='l'&&s[1]=='p'&&s[2]=='t')))return 0;
    for(unsigned i=1;i<n;i++)if(!lower(s[i])&&!digit(s[i])&&s[i]!='-')return 0;
    return 1;
}
static unsigned len(const char *s){unsigned n=0;while(s[n])n++;return n;}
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
static int registry(char *p){
    unsigned n=0;
    while(*p){
        if(n==128)return 0;
        char *q=row(&p),*f[4];struct version v;
        if(!q)return 0;
        for(unsigned i=0;i<4;i++){
            f[i]=q;while(*q&&*q!='\t')q++;
            if(i<3){if(!*q)return 0;*q++=0;}
        }
        if(*q||!eq(f[0],"package")||!component(f[1],len(f[1]))||
           !version(f[2],&v)||!path_ok(f[3]))return 0;
        for(unsigned i=0;i<n;i++)if((eq(f[1],seen[i].name)&&eq(f[2],seen[i].version))||
                                    eq(f[3],seen[i].path))return 0;
        seen[n].name=f[1];seen[n].version=f[2];seen[n++].path=f[3];
        string(f[1]);string(f[2]);string(f[3]);typed(&v);
    }
    *out++=0xa9;return 1;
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
    unsigned n=0;
    while(n<sizeof input){
        long k=syscall3(63,0,(long)(input+n),sizeof input-n);
        if(k==-4)continue;
        if(k<0)return 1;
        if(!k)break;
        n+=k;
    }
    if(!n||n==sizeof input||input[n-1]!='\n')return 1;
    for(unsigned i=0;i<n;i++)if(!input[i])return 1;
    input[n]=0;
    char *p=input,*head=row(&p);
    if(!(eq(head,"CAO-REGISTRY\t1")?registry(p):eq(head,"CAC1")&&constraints(p)))return 1;
    unsigned char *s=output;
    while(s<out){
        long k=syscall3(64,1,(long)s,out-s);
        if(k==-4)continue;
        if(k<=0)return 1;
        s+=k;
    }
    return 0;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nbl entry\nmov x8,#93\nsvc #0\n");
#else
__asm__(".text\n.globl _start\n_start:\ncall entry\nli a7,93\necall\n");
#endif
