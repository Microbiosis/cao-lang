/* Direct UA1 thread services. Public buffers are little-endian. */
#define _POSIX_C_SOURCE 200809L
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#include <windows.h>
typedef HANDLE worker_t;
typedef CRITICAL_SECTION mutex_t;
typedef CONDITION_VARIABLE cv_t;
#define WORKER_RET DWORD WINAPI
#define WORKER_OK 0
typedef DWORD (WINAPI *worker_fn)(void *);
static int sync_init(mutex_t *m,cv_t *cv) {
    if(!InitializeCriticalSectionAndSpinCount(m,0))return 0;
    InitializeConditionVariable(cv);
    return 1;
}
static void sync_destroy(mutex_t *m,cv_t *cv){(void)cv;DeleteCriticalSection(m);}
static void lock(mutex_t *m){EnterCriticalSection(m);}
static void unlock(mutex_t *m){LeaveCriticalSection(m);}
static void wait_cv(mutex_t *m,cv_t *cv){if(!SleepConditionVariableCS(cv,m,INFINITE))abort();}
static void notify(cv_t *cv){WakeAllConditionVariable(cv);}
static int launch(worker_t *w,worker_fn f,void *a){*w=CreateThread(NULL,0,f,a,0,NULL);return *w!=NULL;}
static void finish(worker_t w){if(WaitForSingleObject(w,INFINITE)!=WAIT_OBJECT_0)abort();CloseHandle(w);}
static void delay_ms(unsigned ms){if(ms)Sleep(ms);}
#else
#include <errno.h>
#include <pthread.h>
#include <time.h>
typedef pthread_t worker_t;
typedef pthread_mutex_t mutex_t;
typedef pthread_cond_t cv_t;
#define WORKER_RET void *
#define WORKER_OK NULL
typedef void *(*worker_fn)(void *);
static int sync_init(mutex_t *m,cv_t *cv) {
    if(pthread_mutex_init(m,NULL))return 0;
    if(pthread_cond_init(cv,NULL)){pthread_mutex_destroy(m);return 0;}
    return 1;
}
static void sync_destroy(mutex_t *m,cv_t *cv){if(pthread_cond_destroy(cv)||pthread_mutex_destroy(m))abort();}
static void lock(mutex_t *m){if(pthread_mutex_lock(m))abort();}
static void unlock(mutex_t *m){if(pthread_mutex_unlock(m))abort();}
static void wait_cv(mutex_t *m,cv_t *cv){if(pthread_cond_wait(cv,m))abort();}
static void notify(cv_t *cv){if(pthread_cond_broadcast(cv))abort();}
static int launch(worker_t *w,worker_fn f,void *a){return !pthread_create(w,NULL,f,a);}
static void finish(worker_t w){if(pthread_join(w,NULL))abort();}
static void delay_ms(unsigned ms){
    struct timespec t={(time_t)(ms/1000),(long)(ms%1000)*1000000L};
    while(ms && nanosleep(&t,&t)<0 && errno==EINTR){}
}
#endif

enum { UA_OK=0, UA_NOT_FOUND=1, UA_INVALID=2, UA_RANGE=3, UA_STATE=4, UA_BACKEND=7, UA_LIMIT=8 };
enum { AT_CAP=8, AT_WORKERS=2, AT_MAX_DELAY=2000, AT_MAX_RECORDS=64 };
enum { AT_FREE, AT_QUEUED, AT_RUNNING, AT_DONE };
enum { AT_SQUARE=1, AT_POLL=2, AT_JOIN=3, AT_SHUTDOWN=4, AT_POPCOUNT=17, AT_FNV1A=18 };
typedef struct { unsigned state,ms,op; uint32_t x; } at_slot;
typedef struct {
    mutex_t m;
    cv_t cv;
    unsigned q[AT_CAP],head,count,closing,started;
    worker_t threads[AT_WORKERS];
    at_slot slots[AT_CAP];
} at_pool;

static uint32_t load16(const uint8_t*p){return (uint32_t)p[0]|(uint32_t)p[1]<<8;}
static uint32_t load32(const uint8_t*p){return load16(p)|load16(p+2)<<16;}
static void store32(uint8_t*p,uint32_t x){p[0]=(uint8_t)x;p[1]=(uint8_t)(x>>8);p[2]=(uint8_t)(x>>16);p[3]=(uint8_t)(x>>24);}
static uint32_t at_exec(unsigned op,uint32_t x){
    if(op==AT_SQUARE)return x*x;
    if(op==AT_POPCOUNT){uint32_t c=0;while(x){x&=x-1;++c;}return c;}
    uint32_t h=UINT32_C(2166136261);
    for(unsigned j=0;j<4;++j){h=(h^(x&255))*UINT32_C(16777619);x>>=8;}
    return h;
}
static WORKER_RET at_work(void *v){
    at_pool *p=v;
    lock(&p->m);
    for(;;){
        while(!p->count&&!p->closing)wait_cv(&p->m,&p->cv);
        if(!p->count&&p->closing)break;
        at_slot *s=p->slots+p->q[p->head];
        const unsigned op=s->op,ms=s->ms;
        uint32_t x=s->x;
        p->head=(p->head+1)%AT_CAP;
        --p->count;
        s->state=AT_RUNNING;
        unlock(&p->m);
        delay_ms(ms);
        x=at_exec(op,x);
        lock(&p->m);
        s->x=x;
        s->state=AT_DONE;
        notify(&p->cv);
    }
    unlock(&p->m);
    return WORKER_OK;
}
static void at_drain(at_pool*p){
    lock(&p->m);p->closing=1;notify(&p->cv);unlock(&p->m);
    for(unsigned i=0;i<p->started;++i)finish(p->threads[i]);
    sync_destroy(&p->m,&p->cv);
}
static int at_shutdown(const uint8_t*p){return p[0]==AT_SHUTDOWN&&p[1]==255&&!load16(p+2)&&!load32(p+4);}
static unsigned async_batch(const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    if(n>AT_MAX_RECORDS*8)return UA_LIMIT;
    if(n%8)return UA_INVALID;
    for(size_t i=0;i+8<n;i+=8)if(at_shutdown(p+i))return UA_INVALID;
    if(!n)return UA_OK;
    uint8_t *r=malloc(n);
    if(!r)return UA_BACKEND;
    at_pool pool={0};
    if(!sync_init(&pool.m,&pool.cv)){free(r);return UA_BACKEND;}
    for(;pool.started<AT_WORKERS;++pool.started)
        if(!launch(&pool.threads[pool.started],at_work,&pool)){
            at_drain(&pool);free(r);return UA_BACKEND;
        }
    for(size_t i=0;i<n;i+=8){
        const unsigned op=p[i],id=p[i+1],ms=load16(p+i+2);
        const uint32_t arg=load32(p+i+4);
        const int submit=op==AT_SQUARE||op==AT_POPCOUNT||op==AT_FNV1A;
        unsigned phase=0,status=UA_OK;
        uint32_t value=0;
        if(at_shutdown(p+i)){
            /* Valid shutdown is necessarily the last record; drain below. */
        }else if(id>=AT_CAP||(!submit&&op!=AT_POLL&&op!=AT_JOIN)||(submit?ms>AT_MAX_DELAY:ms||arg)){
            status=UA_INVALID;
        }else{
            lock(&pool.m);
            at_slot *s=pool.slots+id;
            if(submit){
                if(s->state!=AT_FREE)status=UA_STATE;
                else{
                    *s=(at_slot){AT_QUEUED,ms,op,arg};
                    pool.q[(pool.head+pool.count)%AT_CAP]=id;
                    ++pool.count;
                    notify(&pool.cv);
                }
            }else if(s->state==AT_FREE)status=UA_STATE;
            else{
                if(op==AT_JOIN)while(s->state!=AT_DONE)wait_cv(&pool.m,&pool.cv);
                if(s->state==AT_DONE){phase=2;value=s->x;if(op==AT_JOIN)s->state=AT_FREE;}
                else phase=1;
            }
            unlock(&pool.m);
        }
        r[i]=(uint8_t)op;r[i+1]=(uint8_t)id;r[i+2]=(uint8_t)phase;r[i+3]=(uint8_t)status;
        store32(r+i+4,value);
    }
    at_drain(&pool);
    *out=r;*z=n;
    return UA_OK;
}
enum { MAP, SUM, XOR, MIN, MAX };
enum { ADD=1, MUL, BXOR, AND, ROL, SHR, ADD_INDEX, XOR_INDEX };
enum { MAX_WORKERS=8, MAX_OPS=64, MAX_ITEMS=1048576 };

typedef struct { uint8_t op; uint32_t arg; } step;
typedef struct {
    uint32_t *data;
    const step *steps;
    uint32_t begin, end, result;
    uint8_t nsteps, mode;
} shard;

static uint32_t mapped(uint32_t x,uint32_t i,const step *st,uint8_t k) {
    for (unsigned n=0;n<k;++n) {
        uint32_t a=st[n].arg;
        switch(st[n].op) {
            case ADD: x+=a; break;
            case MUL: x*=a; break;
            case BXOR: x^=a; break;
            case AND: x&=a; break;
            case ROL: if(a) x=(x<<a)|(x>>(32-a)); break;
            case SHR: x>>=a; break;
            case ADD_INDEX: x+=i; break;
            case XOR_INDEX: x^=i; break;
            default: break; /* parser rejects every unknown op */
        }
    }
    return x;
}
static uint32_t zero_for(uint8_t mode) { return mode==MIN ? UINT32_MAX : 0; }
static uint32_t combine(uint8_t mode,uint32_t a,uint32_t b) {
    switch(mode) {
        case SUM: return a+b;
        case XOR: return a^b;
        case MIN: return a<b?a:b;
        case MAX: return a>b?a:b;
        default: return a;
    }
}
static WORKER_RET work(void *context) {
    shard *d=context;
    uint32_t a=zero_for(d->mode);
    for (uint32_t i=d->begin;i<d->end;++i) {
        const uint32_t x=mapped(d->data[i],i,d->steps,d->nsteps);
        if(d->mode==MAP) d->data[i]=x;
        else a=combine(d->mode,a,x);
    }
    d->result=a;
    return WORKER_OK;
}
static int batch(uint32_t *data,uint32_t n,const step *steps,uint8_t ns,
                 uint8_t mode,unsigned used,uint32_t *result) {
    shard shards[MAX_WORKERS];
    worker_t threads[MAX_WORKERS];
    unsigned launched=0;
    uint32_t v=zero_for(mode);
    for(unsigned i=0;i<used;++i) {
        /* n is capped; multiplication cannot overflow. Each range is nonempty. */
        shards[i]=(shard){data,steps,n*i/used,n*(i+1)/used,0,ns,mode};
    }
    if(used==1) {
        (void)work(&shards[0]); /* serial reference route, no extra OS worker */
    } else {
        for(;launched<used;++launched)
            if(!launch(&threads[launched],work,&shards[launched])) break;
        for(unsigned i=0;i<launched;++i) finish(threads[i]);
        if(launched!=used) return 0;
    }
    if(mode!=MAP) for(unsigned i=0;i<used;++i) v=combine(mode,v,shards[i].result);
    *result=v;
    return 1;
}

static unsigned parallel_batch(const uint8_t*p,size_t n,uint8_t**out,size_t*z){
    if(n<8)return UA_INVALID;
    const uint8_t mode=p[0],desired=p[1],ns=p[2];
    const uint32_t count=load32(p+4);
    /* Preserve UA's adapter-level size validation order. */
    if(count>MAX_ITEMS||ns>MAX_OPS)return UA_RANGE;
    if(n!=8u+8u*(size_t)ns+4u*(size_t)count||mode>MAX||p[3])return UA_INVALID;
    if(!desired||desired>MAX_WORKERS||(!count&&(mode==MIN||mode==MAX)))return UA_RANGE;
    step program[MAX_OPS];
    for(unsigned i=0;i<ns;++i){
        const uint8_t *q=p+8+8u*i;
        const uint8_t op=q[0];
        const uint32_t arg=load32(q+4);
        if(op<ADD||op>XOR_INDEX||q[1]||q[2]||q[3])return UA_INVALID;
        if(((op==ROL||op==SHR)&&arg>31)||((op==ADD_INDEX||op==XOR_INDEX)&&arg))return UA_RANGE;
        program[i]=(step){op,arg};
    }
    uint32_t *data=count?malloc((size_t)count*sizeof *data):NULL;
    if(count&&!data)return UA_BACKEND;
    const uint8_t *q=p+8+8u*ns;
    for(uint32_t i=0;i<count;++i)data[i]=load32(q+4u*i);
    const uint8_t used=(uint8_t)(desired<count?desired:count);
    uint32_t result=0;
    if(!batch(data,count,program,ns,mode,used,&result)){free(data);return UA_BACKEND;}
    uint32_t outputs=mode==MAP?count:1;
    const size_t bytes=5+4u*(size_t)outputs;
    uint8_t *r=malloc(bytes);
    if(!r){free(data);return UA_BACKEND;}
    r[0]=used;
    store32(r+1,outputs);
    for(uint32_t i=0;i<outputs;++i)store32(r+5+4u*i,mode==MAP?data[i]:result);
    free(data);
    *out=r;*z=bytes;
    return UA_OK;
}
unsigned ua_concurrency(uint16_t service,uint16_t method,const uint8_t*p,size_t n,uint8_t **out,size_t*z){
    *out=NULL;*z=0;
    if(method!=1)return UA_NOT_FOUND;
    if(service==6)return async_batch(p,n,out,z);
    if(service==7)return parallel_batch(p,n,out,z);
    return UA_NOT_FOUND;
}
