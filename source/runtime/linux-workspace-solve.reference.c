// SPDX-License-Identifier: MIT
// Development reference for the CDP2 Cao byte emitters, Linux x64/ARM64/RV64.
// Runtime is freestanding: exact EOF, mmap/mremap, read/write/exit only.
typedef unsigned int u32;
typedef unsigned long U;
#define NONE ((u32)~0u)
#define MAX_U ((U)~0ul)
#define RETRIES 512u
#if defined(__x86_64__)
enum { READ=0, WRITE=1, MMAP=9, MREMAP=25 };
static long sc(long n,long a,long b,long c,long d,long e,long f) {
    register long r10 __asm__("r10")=d, r8 __asm__("r8")=e, r9 __asm__("r9")=f;
    long out;
    __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory","cc");
    return out;
}
#elif defined(__aarch64__)
enum { READ=63, WRITE=64, MMAP=222, MREMAP=216 };
static long sc(long n,long a,long b,long c,long d,long e,long f) {
    register long nr __asm__("x8")=n, r0 __asm__("x0")=a, r1 __asm__("x1")=b, r2 __asm__("x2")=c;
    register long r3 __asm__("x3")=d, r4 __asm__("x4")=e, r5 __asm__("x5")=f;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory","cc");
    return r0;
}
#elif defined(__riscv) && __riscv_xlen == 64
enum { READ=63, WRITE=64, MMAP=222, MREMAP=216 };
static long sc(long n,long a,long b,long c,long d,long e,long f) {
    register long nr __asm__("a7")=n, r0 __asm__("a0")=a, r1 __asm__("a1")=b, r2 __asm__("a2")=c;
    register long r3 __asm__("a3")=d, r4 __asm__("a4")=e, r5 __asm__("a5")=f;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory");
    return r0;
}
#else
#error requires one of Linux x64, ARM64, RV64
#endif
static void *alloc(U count,U width) {
    if(!count||!width||count>MAX_U/width)return (void*)0;
    long r=sc(MMAP,0,count*width,3,34,-1,0); // MAP_PRIVATE|MAP_ANONYMOUS
    return r<0 ? (void*)0 : (void*)r;
}
static int read_all(u32 **data,U *words) {
    U cap=16384,n=0;
    unsigned char *b=alloc(cap,1);
    if(!b)return 4;
    for(;;) {
        if(n==cap) {
            if(cap>MAX_U/2)return 4;
            long r=sc(MREMAP,(long)b,cap,cap*2,1,0,0);
            if(r<0)return 4;
            b=(unsigned char*)r;cap*=2;
        }
        // Bound each syscall by the actual mapped space and a normal I/O chunk.
        U room=cap-n;if(room>65536)room=65536;
        long r=sc(READ,0,(long)(b+n),room,0,0,0);
        if(r==-4)continue;
        if(r<0)return 1;
        if(!r)break;
        n+=(U)r;
    }
    if(n%4)return 1;
    *data=(u32*)b;*words=n/4;
    return 0;
}
static int write_all(const void *p,U n) {
    const unsigned char *b=p;
    while(n){
        U room=n>65536?65536:n;
        long r=sc(WRITE,1,(long)b,room,0,0,0);
        if(r==-4)continue;
        if(r<=0)return 1;
        b+=r;n-=(U)r;
    }
    return 0;
}
typedef struct {const u32 *begin,*end;} Row;
typedef struct {u32 slot,next,chosen;int attempted;} Choice;
static u32 n,m,root_n,use_n;
static const u32 *roots,*uses;
static u32 *offsets,*selected,*available,*queue;
static Row *rows;
static U *active,*blocked,*indegree;
static Choice *stack;
// Ordered minimum of active unassigned slots and exact invalid-slot count.
// Point updates cost O(log n); deterministic descent never scans every slot.
static u32 *pending;
static unsigned char *invalid;
static U leaf,bad_count;
static void refresh(u32 s) {
    int bad=active[s]&&(!available[s]||(selected[s]!=NONE&&blocked[selected[s]]));
    if(bad!=invalid[s]) {
        if(bad)bad_count++;else bad_count--;
        invalid[s]=(unsigned char)bad;
    }
    u32 next=active[s]&&selected[s]==NONE?s:NONE;
    U k=leaf+s;
    if(pending[k]==next)return;
    pending[k]=next;
    while(k>1) {
        k/=2;
        u32 a=pending[k*2],b=pending[k*2+1],v=a<b?a:b;
        if(pending[k]==v)break;
        pending[k]=v;
    }
}
static int parse(const u32 *f,U len) {
    if(len<5||f[0]!=0x32504443u)return 1;
    n=f[1];m=f[2];root_n=f[3];use_n=f[4];
    if(!n||!m||!root_n||root_n>n||use_n>n)return 1;
    // Every declared slot and candidate owes at least one actual word.
    // Check before allocation, not against a fixed artificial capacity.
    if((U)n+m+root_n+use_n>len-5)return 1;
    roots=f+5;uses=roots+root_n;
    for(u32 i=0;i<root_n;i++)if(roots[i]>=n||(i&&roots[i-1]>=roots[i]))return 1;
    for(u32 i=0;i<use_n;i++)if(uses[i]>=n||(i&&uses[i-1]>=uses[i]))return 1;
    const u32 *p=uses+use_n,*end=f+len;
    offsets=alloc((U)n+1,sizeof *offsets);rows=alloc(m,sizeof *rows);
    if(!offsets||!rows)return 4;
    U sum=0;
    for(u32 i=0;i<n;i++){sum+=*p++;if(sum>m)return 1;offsets[i+1]=(u32)sum;}
    if(sum!=m)return 1;
    for(u32 i=0;i<m;i++) {
        if(p==end)return 1;
        u32 req=*p++;
        if((U)req>(U)(end-p)/2)return 1;
        rows[i].begin=p;
        while(req--) {
            if(end-p<2)return 1;
            u32 slot=*p++,count=*p++;
            if(slot>=n||(U)count>(U)(end-p)||count>offsets[slot+1]-offsets[slot])return 1;
            for(u32 j=0;j<count;j++){
                u32 k=p[j];
                if(k<offsets[slot]||k>=offsets[slot+1]||(j&&p[j-1]>=k))return 1;
            }
            p+=count;
        }
        rows[i].end=p;
    }
    if(p!=end)return 1;
    selected=alloc(n,sizeof *selected);available=alloc(n,sizeof *available);
    active=alloc(n,sizeof *active);blocked=alloc(m,sizeof *blocked);
    indegree=alloc(n,sizeof *indegree);queue=alloc(n,sizeof *queue);
    stack=alloc(n,sizeof *stack);
    if(!selected||!available||!active||!blocked||!indegree||!queue||!stack)return 4;
    for(u32 i=0;i<n;i++){selected[i]=NONE;available[i]=offsets[i+1]-offsets[i];}
    leaf=1;
    while(leaf<n)leaf*=2;
    pending=alloc(leaf*2,sizeof *pending);invalid=alloc(n,sizeof *invalid);
    if(!pending||!invalid)return 4;
    for(U i=1;i<leaf*2;i++)pending[i]=NONE;
    for(u32 j=0;j<root_n;j++){active[roots[j]]=1;refresh(roots[j]);}
    return 0;
}
// A candidate adds/removes each of its requirements, preserving the exact
// conjunction of all active allowed lists. A zero list prohibits that slot.
static void apply(u32 i,int add) {
    const u32 *p=rows[i].begin,*end=rows[i].end;
    while(p!=end){
        u32 slot=*p++,count=*p++;
        const u32 *good=p,*last=p+count;
        p=last;
        if(add)active[slot]++;else active[slot]--;
        for(u32 j=offsets[slot];j<offsets[slot+1];j++){
            if(good!=last&&*good==j){good++;continue;}
            if(add){if(!blocked[j]++)available[slot]--;}
            else {if(!--blocked[j])available[slot]++;}
        }
        refresh(slot);
    }
}
static int complete(void) {
    for(u32 j=0;j<use_n;j++)if(!active[uses[j]])return 0;
    // Independent Kahn walk over precisely the selected dependency edges.
    U total=0,head=0,tail=0;
    for(u32 s=0;s<n;s++)indegree[s]=0;
    for(u32 s=0;s<n;s++)if(active[s]){
        total++;
        const Row *row=&rows[selected[s]];
        for(const u32 *p=row->begin;p!=row->end;){u32 t=*p++;u32 k=*p++;indegree[t]++;p+=k;}
    }
    for(u32 s=0;s<n;s++)if(active[s]&&!indegree[s])queue[tail++]=s;
    while(head<tail){
        const Row *row=&rows[selected[queue[head++]]];
        for(const u32 *p=row->begin;p!=row->end;){u32 t=*p++;u32 k=*p++;p+=k;if(!--indegree[t])queue[tail++]=t;}
    }
    return tail==total;
}
static int search(void) {
    U depth=0;u32 retries=0;
    for(;;){
        if(!bad_count){
            u32 need=pending[1];
            if(need==NONE){if(complete())return 0;}
            else {
                stack[depth++]=(Choice){need,offsets[need],NONE,0};
            }
        }
        // Iterative DFS: unwind only selected candidates, never the C stack.
        int advanced=0;
        while(depth){
            Choice *c=&stack[depth-1];
            if(c->chosen!=NONE){apply(c->chosen,0);selected[c->slot]=NONE;refresh(c->slot);c->chosen=NONE;}
            while(c->next<offsets[c->slot+1]){
                u32 i=c->next++;
                if(blocked[i])continue;
                // Count only another currently eligible candidate in this
                // decision frame. Skipped exclusions and deterministic
                // descent/unwind do not spend the alternate-branch budget.
                if(c->attempted&&++retries>RETRIES)return 3;
                c->attempted=1;
                c->chosen=i;selected[c->slot]=i;refresh(c->slot);apply(i,1);
                advanced=1;break;
            }
            if(advanced)break;
            depth--;
        }
        if(!advanced)return 2;
    }
}
__attribute__((used,noinline)) static long entry(void) {
    u32 *frame;U words;
    int rc=read_all(&frame,&words);if(rc)return rc;
    rc=parse(frame,words);if(rc)return rc;
    rc=search();if(rc)return rc;
    const unsigned char tag=0xa7;
    if(write_all(&tag,1))return 1;
    return write_all(selected,(U)n*sizeof *selected);
}
#if defined(__x86_64__)
__asm__(".text\n.globl _start\n_start:\ncall entry\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n");
#elif defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nbl entry\nmov x8,#93\nsvc #0\n");
#else
__asm__(".text\n.globl _start\n_start:\ncall entry\nli a7,93\necall\n");
#endif
