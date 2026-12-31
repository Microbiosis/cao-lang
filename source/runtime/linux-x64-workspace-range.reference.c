// SPDX-License-Identifier: MIT
#define CAO_ROLE_VECTOR_TOOL
#define CAO_REGISTRY_VECTOR_TOOL
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"

static struct requirement {
    char name[65], raw[66];
    unsigned mode;
    unsigned long v[3];
    int parent;
} *req;
static unsigned req_capacity;
static unsigned reqs,visits,loads;
static int exhausted;
#include "linux-workspace-version.reference.h"
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
static struct parsed_version *versions;
#else
static struct parsed_version versions[128];
#endif
static int version_cmp(const unsigned long a[3],const unsigned long b[3]){
    for(int i=0;i<3;i++)if(a[i]!=b[i])return a[i]<b[i]?-1:1;
    return 0;
}
// Exact pins preserve the entire version string, including build metadata.
static int matches(const struct requirement *r,unsigned candidate){
    if(!r->mode)return eq(r->raw,candidates[candidate].version);
    if(versions[candidate].pre)return 0;
    const unsigned long *v=versions[candidate].core;
    int cmp=version_cmp(v,r->v);
    if(cmp<0||v[0]!=r->v[0])return 0;
    if(r->mode==2||!r->v[0]) {
        if(v[1]!=r->v[1])return 0;
        if(r->mode==1&&!r->v[1]&&v[2]!=r->v[2])return 0;
    }
    return 1;
}
static int require(const char *name,const char *v,int parent){
    if(!grow_vector((void**)&req,&req_capacity,reqs+1,sizeof *req)){exhausted=1;return 0;}
    if(!ident(name))return 0;
    struct requirement *r=req+reqs;
    r->mode=*v=='^'?1:*v=='~'?2:0;
    unsigned length=0;
    for(;v[length];length++)if(length==65)return 0;
    struct parsed_version parsed;
    if(!parse_version(v+(r->mode!=0),&parsed)||
       (r->mode&&(parsed.pre||parsed.build)))return 0;
    for(unsigned i=0;i<3;i++)r->v[i]=parsed.core[i];
    for(unsigned i=0;i<=length;i++)r->raw[i]=v[i];
    for(unsigned j=0;;j++)if(!(r->name[j]=name[j]))break;
    r->parent=parent;
    reqs++;return 1;
}
static int read_workspace(const char *path,const char *tool){
    char *p=fresh_read_dynamic(regular(AT_FDCWD,path),tool,workspace_digest,0),*r[4];
    if(!p)return 0;
    char *head=row(&p);
    if(eq(head,"CAO-WORKSPACE\t2")){
        if(!columns(row(&p),r,2)||!eq(r[0],"allow")||effect_mask(r[1])<0)return 0;
    }
    else if(eq(head,"CAO-OBJECT-WORKSPACE\t1"))discover_mode=1;
    else if(!eq(head,"CAO-WORKSPACE\t1"))return 0;
    while(*p){
        char *line=row(&p);
        if(same(line,"require\t",8)){
            if(!columns(line,r,3)||!require(r[1],r[2],-1))return 0;
        }else{
            if(use_len==128||!columns(line,r,4)||!eq(r[0],"use")||!ident(r[1])||
               !eq(r[2],"fragment")||!ident(r[3]))return 0;
            if(discover_mode){
                if(use_len==OBJECT_EXPLICIT)return 0;
                for(unsigned j=0;j<use_len;j++)if(eq(raw_use[j].name,r[1])&&eq(raw_use[j].entry,r[3]))return 0;
                requested[use_len].package=r[1];requested[use_len].entry=r[3];
                discover_explicit++;
            }
            raw_use[use_len].name=r[1];raw_use[use_len++].entry=r[3];
        }
    }
    if(discover_mode){if(!OBJECT_EXPLICIT_OK(use_len))return 0;requested_count=use_len;}
    return reqs&&use_len;
}
// Reuse the canonical package entry reader. This variant receives unsolved
// dependency rows and appends constraints instead of selecting exact pins.
static int load_pin(struct fresh_pin *b,int dir,const char *tool,int parent){
    char *p=fresh_read(regular(dir,"cao.package"),tool,b->manifest,scan),*r[4];
    if(!p||!eq(row(&p),"CAO-PACKAGE\t1")||!columns(row(&p),r,3)||
       !eq(r[0],"package")||!eq(r[1],b->c->name)||!eq(r[2],b->c->version)||
       !columns(row(&p),r,2)||!eq(r[0],"license")||!hex64(r[1])||!*p)return 0;
    char *kinds[128],*entries[128];
    for(unsigned u=0;u<use_len;u++)if(eq(raw_use[u].name,b->c->name))raw_use[u].digest[0]=0;
    for(int n=0;*p;n++){
        if(n==128||!columns(row(&p),r,4)||!eq(r[0],"file")||
           !(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||
           !ident(r[2])||!hex64(r[3]))return 0;
        for(int j=0;j<n;j++)if(eq(kinds[j],r[1])&&eq(entries[j],r[2]))return 0;
        kinds[n]=r[1];entries[n]=r[2];
        if(eq(r[1],"fragment"))for(unsigned u=0;u<use_len;u++)
            if(eq(raw_use[u].name,b->c->name)&&eq(raw_use[u].entry,r[2]))
                for(int j=0;j<65;j++)raw_use[u].digest[j]=r[3][j];
    }
    for(unsigned u=0;u<use_len;u++)
        if(eq(raw_use[u].name,b->c->name)&&!raw_use[u].digest[0])return 0;
    int d=S(openat,dir,"cao.deps",O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(d==-2){b->deps[0]='-';b->deps[1]=0;return 1;}
    if(d<0)return 0;
    S(close,d,0,0);
    unsigned long len=0;
    char *buf=fresh_read_dynamic(regular(dir,"cao.deps"),tool,b->deps,&len);
    p=buf;int ok=0;
    if(!p)goto out;
    char *head=row(&p);
    int v2=eq(head,"CAO-DEPS\t2");
    if(!v2&&!eq(head,"CAO-DEPS\t1"))goto out;
    while(*p){
        char *line=row(&p);
        if(v2&&same(line,"effect\t",7)){
            if(!columns(line,r,4)||effect_mask(r[3])<0)goto out;
        }else if(!columns(line,r,3)||!eq(r[0],"require")||!require(r[1],r[2],parent))goto out;
    }
    ok=1;
out:
    if(buf)S(munmap,buf,len+1,0);
    return ok;
}
static int pin(const char *name){return selected_name(name);}
static int complete(void){
    for(unsigned i=0;i<use_len;i++)if(pin(raw_use[i].name)<0)return 0;
    if(!graph_begin(selected_len))return 0;
    for(unsigned i=0;i<reqs;i++){
        int p=pin(req[i].name);
        if(p<0||!graph_add((unsigned)p,req[i].parent))return 0;
    }
    return graph_complete();
}
// Candidate order for ranges: highest numeric core, then smallest raw tag.
// Prereleases are eligible only for exact pins (at most one matching row).
static int better(unsigned a,unsigned b){
    int cmp=version_cmp(versions[a].core,versions[b].core);
    return cmp>0||(cmp==0&&rank(candidates[a].version,candidates[b].version)<0);
}
/* Explicit DFS stack. Bound search work (not graph width or depth), and
   retain the existing deterministic lexical-name/version preference. */
struct solve_frame {char need[65];int ceiling;unsigned cursor;};
static int solve(int root,const char *tool){
    struct solve_frame *frames=role_alloc((unsigned long)candidates_len*sizeof *frames);
    if(!frames)return 0;
    int okay=0,enter=1;
    while(!exhausted){
        if(enter){
            if(++visits>12000){exhausted=1;break;}
            const char *need=0;int fits=1;
            for(unsigned i=0;i<reqs;i++){
                struct requirement *r=req+i;
                int p=pin(r->name);
                if(p>=0){
                    if(!matches(r,fresh_pins[p].c-candidates)){fits=0;break;}
                }else if(!need||rank(r->name,need)<0)need=r->name;
            }
            if(fits&&!need){if(complete()){okay=1;break;}fits=0;}
            if(!fits||selected_len>=candidates_len)goto backtrack;
            struct solve_frame *f=frames+selected_len;
            string_copy(f->need,need);f->ceiling=-1;f->cursor=reqs;
            enter=0;
        }
        struct solve_frame *f=frames+selected_len;
        int best=-1;
        for(unsigned j=0;j<candidates_len;j++){
            struct candidate *c=candidates+j;
            if(!eq(c->name,f->need)||(f->ceiling>=0&&!better(f->ceiling,j))||
               (best>=0&&!better(j,best)))continue;
            int fits=1;
            for(unsigned i=0;i<reqs;i++)if(eq(req[i].name,f->need)&&!matches(req+i,j)){fits=0;break;}
            if(fits)best=j;
        }
        if(best<0)goto backtrack;
        f->ceiling=best;
        if(++loads>12000){exhausted=1;break;}
        unsigned slot=selected_len++;
        struct fresh_pin *b=fresh_pins+slot;
        b->c=candidates+best;selected_by_name[b->c->group]=slot+1;
        int dir=subdir(root,b->c->path);
        if(dir<0){exhausted=1;break;}
        int good=load_pin(b,dir,tool,slot);
        S(close,dir,0,0);
        if(*locked_snapshot)REMOVE_FILE(locked_snapshot);
        if(*digest)REMOVE_FILE(digest);
        if(good){enter=1;continue;}
        selected_by_name[b->c->group]=0;selected_len=slot;reqs=f->cursor;
        continue;
backtrack:
        if(!selected_len)break;
        selected_len--;
        selected_by_name[fresh_pins[selected_len].c->group]=0;
        reqs=frames[selected_len].cursor;enter=0;
    }
    S(munmap,frames,(unsigned long)candidates_len*sizeof *frames,0);
    return okay;
}
__attribute__((used,noinline)) static long range_main(long argc,char **a){
#ifdef CAO_TARGET_REPLAY
    if(argc>=3&&eq(a[1],"--runner")){
        if(a[2][0]!='/')return 1;
        runner=a[2]; a+=2; argc-=2;
    }
#endif
    int object_only=0;
#ifndef CAO_TARGET_REPLAY
    if(argc==7&&eq(a[1],"--objects")){object_only=1;a++;argc--;}
#endif
    if(argc!=6)return 1;
    for(int i=1;i<6;i++)if(a[i][0]!='/')return 1;
    int root=S(openat,AT_FDCWD,a[3],DIRFLAGS),fd=-1,staged=0,ready=0,ok=0;
    if(root<0||!registry_exact(root)||!set_stage(a[5]))goto out;
    staged=1;
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
    versions=role_alloc((unsigned long)candidates_len*sizeof *versions);
    if(!versions)goto out;
#endif
    for(unsigned i=0;i<candidates_len;i++){
        const char *v=candidates[i].version;
        unsigned n=0;
        while(v[n]&&n<65)n++;
        if(n>64||!parse_version(v,versions+i))goto out;
    }
    if(!join(locked_snapshot,stage,"/metadata")||!join(digest,stage,"/digest")||
       !join(fresh_lock,stage,"/cao.resolved")||!join(fresh_plan,stage,"/plan")||
       !read_workspace(a[4],a[2])||!solve(root,a[2]))goto out;
#ifndef CAO_TARGET_REPLAY
    if(discover_mode!=object_only)goto out;
#else
    (void)object_only;
#endif
    if(discover_mode){
        for(unsigned i=0;i<selected_len;i++){
            struct fresh_pin *b=fresh_pins+i;
            int dir=subdir(root,b->c->path);
            if(dir<0)goto out;
            int good=collect_manifest(dir,b->c->name,b->c->version,b->manifest,a[2]);
            S(close,dir,0,0);if(!good)goto out;
        }
        if(!requested_complete())goto out;
        for(unsigned i=0;i<OBJECT_BASE;i++)if(!eq(raw_use[i].digest,requested[i].hash))goto out;
#ifdef CAO_TARGET_REPLAY
        /* The final discovered list is canonical and stable. Expand the
           combined use table only after solving, preserving explicit pins. */
        if(discovered_count){
            if(discovered_count>CAO_ARM_RV_PLAN_NAMES-use_len)goto out;
            struct raw_use *expanded=role_alloc((unsigned long)(use_len+discovered_count)*sizeof(*expanded));
            if(!expanded)goto out;
            for(unsigned i=0;i<use_len;i++){
                expanded[i].name=raw_use[i].name;expanded[i].entry=raw_use[i].entry;
                string_copy(expanded[i].digest,raw_use[i].digest);
            }
            raw_use=expanded;
        }
#endif
        for(unsigned i=0;i<discovered_count;i++){
            raw_use[use_len].name=discovered[i].package;
            raw_use[use_len].entry=discovered[i].entry;
            string_copy(raw_use[use_len++].digest,discovered[i].hash);
        }
#ifndef CAO_TARGET_REPLAY
        for(unsigned i=0;i<arc_count;i++){
            raw_use[use_len].name=discovered_arc[i].package;
            raw_use[use_len].entry=discovered_arc[i].entry;
            string_copy(raw_use[use_len++].digest,discovered_arc[i].hash);
        }
        for(unsigned i=0;i<dso_count;i++){
            raw_use[use_len].name=discovered_dso[i].package;
            raw_use[use_len].entry=discovered_dso[i].entry;
            string_copy(raw_use[use_len++].digest,discovered_dso[i].hash);
        }
#endif
    }
    fd=create(fresh_lock);
    if(fd<0||!write_fresh(fd))goto out;
    int closed=S(close,fd,0,0);fd=-1;
    char *args[]={a[1],"--locked",a[2],a[3],a[4],fresh_lock,fresh_plan,0};
#ifdef CAO_TARGET_REPLAY
    char *wrapped[]={a[1],"--runner",runner,"--locked",a[2],a[3],a[4],fresh_lock,fresh_plan,0};
    if(closed==0)ready=child(runner?wrapped:args,-1);
#else
    if(object_only)args[1]="--locked-objects";
    if(closed==0)ready=child(args,-1);
#endif
    if(ready&&sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[5],1)==0)ok=1;
out:
    if(fd>=0)S(close,fd,0,0);
    if(root>=0)S(close,root,0,0);
    if(staged&&!ok){
        if(ready){
            for(unsigned i=0;i<use_len;i++){
                char name[]="/000.cao";number_name(name+1,i);
                if(join(snap,fresh_plan,name))REMOVE_FILE(snap);
            }
            if(join(snap,fresh_plan,"/build.csp"))REMOVE_FILE(snap);
            REMOVE_DIR(fresh_plan);
        }
        if(*fresh_lock)REMOVE_FILE(fresh_lock);
        if(*locked_snapshot)REMOVE_FILE(locked_snapshot);
        if(*digest)REMOVE_FILE(digest);
        REMOVE_DIR(stage);
    }
    return !ok;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl range_main\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall range_main\nli a7,93\necall\n");
#else
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall range_main\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
#endif
