// SPDX-License-Identifier: MIT
// Included by the ARM/RV bundle dispatcher. Keep private object-build
// intermediates outside the directory that can be published.

#include "linux-armrv-object-limits.reference.h"
static char object_workspace[4096],object_frame[4096],object_emitter[4096],object_bytes[4096],object_request[4096],object_bundle[4096];
enum { cbl3_header=216, abi_max=4096 };
static char object_compare[64],object_abi[abi_max+1],role_source_path[4096],object_cache_path[4096];
static char source_chunk[16384],record_chunk[16384];
static char *bundle_source,*bundle_plan;
static unsigned emit_source_len,emit_object_len,bundle_source_cap;
// A private on-disk CMR1 spool avoids a second aggregate RAM copy.
static const char *object_payload_path;
static int automatic_roles;
static unsigned *role_order;

static unsigned le32(const char *p) {
    return (unsigned char)p[0]|(unsigned)(unsigned char)p[1]<<8|
        (unsigned)(unsigned char)p[2]<<16|(unsigned)(unsigned char)p[3]<<24;
}
static int read_fixed(const char *p,void *out,unsigned bound) {
    int fd=regular(AT_FDCWD,p);
    if(fd<0)return -1;
    int n=f_read(fd,out,bound);
    S(close,fd,0,0);
    return n;
}

// Both files here are private snapshots. Format 2 is rejected because
// an effect declaration on the emitter does not govern its ELF payload.
static int ordered_roles(void) {
    char *w=read_table(AT_FDCWD,object_workspace,0,0);
    char *l=read_dependency_lock(AT_FDCWD,res_lock,0);
    if(!w||!l)return 0;
    /* A dependency lock row for every selected fragment is required.
       Allocate role descriptors from actual metadata, not a fixed quota. */
    unsigned capacity=0;
    for(char *p=l;*p;){
        if(same(p,"use\t",4)){if(capacity==CAO_ARM_RV_PLAN_ROLES)return 0;capacity++;}
        while(*p&&*p!='\n')p++;
        if(*p)p++;
    }
    if(!capacity)return 0;
    char **names=role_alloc((unsigned long)capacity*2*sizeof(char*));
    if(!names)return 0;
    char **entries=names+capacity;
    char *head=row(&w),*fields[6];
    int discovery=eq(head,"CAO-OBJECT-WORKSPACE\t1");
    if(!discovery&&!eq(head,"CAO-WORKSPACE\t1"))return 0;
    unsigned uses=0;
    while(*w){
        char *line=row(&w);
        if(same(line,"require\t",8)){
            if(!columns(line,fields,3)||!word(fields[1],0))return 0;
        }else{
            if(uses==capacity||!columns(line,fields,4)||!eq(fields[0],"use")||
               !word(fields[1],0)||!eq(fields[2],"fragment")||!word(fields[3],0))return 0;
            // Different fragments from one locked package are independent objects.
            // Reject only an identical package/fragment selection, not another
            // object from the same package version.
            for(unsigned i=0;i<uses;i++)
                if(eq(names[i],fields[1])&&eq(entries[i],fields[3]))return 0;
            names[uses]=fields[1];entries[uses++]=fields[3];
        }
    }
    if((discovery?(uses!=1&&uses!=3):uses<3)||!eq(row(&l),"CAO-DEPS-LOCK\t1")||!row(&l))return 0;
    automatic_roles=discovery&&uses==1;
    while(*l&&!same(l,"use\t",4))if(!row(&l))return 0;
    for(unsigned i=0;i<uses;i++) {
        if(!columns(row(&l),fields,6)||!eq(fields[0],"use")||
           !eq(fields[1],names[i])||!eq(fields[3],"fragment")||!eq(fields[4],entries[i]))return 0;
    }
    if(discovery)while(*l){
        if(uses==capacity||!columns(row(&l),fields,6)||!eq(fields[0],"use")||
           !word(fields[1],0)||!eq(fields[3],"fragment")||!word(fields[4],0)||
           !same(fields[4],"obj-",4)||!fields[4][4]||!hex64(fields[5]))return 0;
        for(unsigned i=0;i<uses;i++)if(eq(names[i],fields[1])&&eq(entries[i],fields[4]))return 0;
        names[uses]=fields[1];entries[uses++]=fields[4];
    }
    if(*l||uses<3)return 0;
    role_order=role_alloc((unsigned long)uses*sizeof(*role_order));
    if(!role_order)return 0;
    ordered_count=uses;for(unsigned i=0;i<uses;i++)role_order[i]=i+1;return 1;
}
static int input_from(int fd) {
    if(fd<0)return 0;
    if(!fd)return S(fcntl,fd,F_SETFD,0)>=0;
    int ok=S(dup3,fd,0,0)>=0;
    S(close,fd,0,0);
    return ok;
}
static int cached_path(unsigned role) {
    char name[CSP_NAME_BYTES+4]; name[0]='/';name[1]='o';name[2]='b';name[3]='j';
    csp_name(name+4,role-1,0);
    for(unsigned k=4;name[k];k++)if(name[k]=='.'){name[k]=0;break;}
    return join(object_cache_path,stage,name);
}
static void clean_object_stage(void) {
    for(unsigned r=2;r<=ordered_count;r++)
        if(cached_path(r))REMOVE_FILE(object_cache_path);
    if(*object_workspace)REMOVE_FILE(object_workspace);
    if(*object_frame)REMOVE_FILE(object_frame);
    if(*object_emitter)REMOVE_FILE(object_emitter);
    if(*object_bytes)REMOVE_FILE(object_bytes);
    if(*object_request)REMOVE_FILE(object_request);
    if(*object_bundle)REMOVE_FILE(object_bundle);
}

static int emit_object(char **a,unsigned role) {
    char name[CSP_NAME_BYTES];csp_name(name,role-1,1);
    if(!join(snap,res_plan,name)||!input_from(S(openat,AT_FDCWD,"/dev/null",O_RDONLY)))return 0;
    char *compile[]={a[3],snap,object_emitter,0};
    if(!child(compile,-1))return 0;
    int fd=create(object_bytes);
    if(fd<0)return 0;
    char *emit[]={object_emitter,0};
    int ok=child(emit,fd);
    if(S(close,fd,0,0)<0)ok=0;
    return ok;
}
static unsigned role_source_length(const char *path,int metadata_only);
// Classify the private, verified ELF outputs through the same native parser
// which will authorize and link them. No package names encode the ABI role.
// Cache each discovered output exactly once; only the application remains
// explicit. Supplemental objects retain their canonical lock order.
static int classify_roles(char **a){
    unsigned extra=3;
    role_order[1]=role_order[2]=0;
    for(unsigned r=2;r<=ordered_count;r++){
        if(!emit_object(a,r))return 0;
        unsigned n=role_source_length(object_bytes,1);
        if(n<64||!input_from(regular(AT_FDCWD,object_bytes)))return 0;
        int fd=create(object_request);
        if(fd<0)return 0;
        char *cmd[]={a[8],"--classify",0};
        int ok=child(cmd,fd);
        if(S(close,fd,0,0)<0)ok=0;
        unsigned char code[2];
        if(!ok||read_fixed(object_request,code,sizeof code)!=1||
           REMOVE_FILE(object_request)||REMOVE_FILE(object_emitter)||!cached_path(r)||
           sc(__NR_renameat2,AT_FDCWD,(long)object_bytes,AT_FDCWD,(long)object_cache_path,1))return 0;
        if(code[0]==2||code[0]==3){
            unsigned at=code[0]-1;
            if(role_order[at])return 0;
            role_order[at]=r;
        }else if(code[0]==4&&extra<ordered_count)role_order[extra++]=r;
        else return 0;
    }
    return role_order[1]&&role_order[2]&&extra==ordered_count;
}
// Raw sources and bundled descriptors both pin exact private snapshots.
// Only the raw CBL3 source bytes need to be streamed into the record.
static unsigned role_source_length(const char *path,int metadata_only) {
    if(!metadata_only&&!append(role_source_path,0,path))return 0;
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    struct statx st;
    int ok=sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_SIZE,(long)&st)>=0 &&
        (st.stx_mask&STATX_SIZE)&&st.stx_size>0&&st.stx_size<=0xffffffffUL;
    S(close,fd,0,0);
    return ok?(unsigned)st.stx_size:0;
}
static int load_role_object(char **a,unsigned position,int metadata_only){
    unsigned role=role_order[position-1];
    if(automatic_roles&&role>1){
        char name[CSP_NAME_BYTES];csp_name(name,role-1,1);
        if(!join(snap,res_plan,name)||!cached_path(role))return 0;
        object_payload_path=object_cache_path;
    }else{
        if(!emit_object(a,role)||REMOVE_FILE(object_emitter))return 0;
        object_payload_path=object_bytes;
    }
    // Every emitted payload stays as a private regular file through
    // classification, hashing, authoring, reviewed replay and bundling.
    unsigned sl=role_source_length(snap,metadata_only);
    unsigned ol=role_source_length(object_payload_path,1);
    if(!sl||ol<64||read_fixed(object_payload_path,object_compare,sizeof object_compare)!=sizeof object_compare)return 0;
    emit_source_len=sl;emit_object_len=ol;return 1;
}
static void set32(char *p,unsigned x) {
    for(unsigned i=0;i<4;i++)p[i]=x>>(8*i);
}
/* The replay plan pins every independently resolved package fragment.
   For a multi-provider bundle, record the ordered source lengths and the
   exact verified CSP1 SHA-256 rows, then generate CMR1 directly from the
   per-fragment compiler outputs. No synthetic emitter or external packer. */
static int transfer_object(int record,int out);
static int exact_fd(int fd,char *p,unsigned n);
static int exact_eof(int fd);
static int prepare_role(char **a,unsigned role) {
    object_payload_path=0;
    if(role!=3||ordered_count==3)return load_role_object(a,role,0);
    if(ordered_count>CAO_ARM_RV_PLAN_ROLES)return 0;
    unsigned plan_size=5u+65u*ordered_count;
    unsigned count=ordered_count-2,srcat=8,objat=8;
    bundle_source_cap=8+68*count;
    bundle_plan=role_alloc((unsigned long)plan_size+1);
    bundle_source=role_alloc(bundle_source_cap);
    if(!bundle_plan||!bundle_source)return 0;
    int plan_fd=regular(AT_FDCWD,res_csp);
    if(plan_fd<0)return 0;
    int plan_ok=exact_fd(plan_fd,bundle_plan,plan_size)&&exact_eof(plan_fd);
    if(S(close,plan_fd,0,0)<0||!plan_ok||!same(bundle_plan,"CSP1\n",5))return 0;
    char header[8]={'C','M','R','1'};
    for(unsigned j=0;j<4;j++)bundle_source[j]="CMS1"[j];
    set32(bundle_source+4,count);set32(header+4,count);
    int fd=create(object_bundle);if(fd<0)return 0;
    int ok=write_full(fd,header,sizeof header);
    for(unsigned r=3;r<=ordered_count&&ok;r++){
        char *rowhash=bundle_plan+5+65*(role_order[r-1]-1);
        if(rowhash[64]!='\n'){ok=0;break;}
        for(unsigned j=0;j<64;j++)if(!((rowhash[j]>='0'&&rowhash[j]<='9')||(rowhash[j]>='a'&&rowhash[j]<='f')))ok=0;
        if(!ok||!load_role_object(a,r,1)){ok=0;break;}
        unsigned sl=emit_source_len,ol=emit_object_len;
        if(objat>CAO_ARM_RV_PAYLOAD_MAX-4||ol>CAO_ARM_RV_PAYLOAD_MAX-objat-4||(!same(object_compare,"\177ELF\2\1\1",7)&&!(r>3&&ol>=8&&same(object_compare,"!<arch>\n",8)))){ok=0;break;}
        set32(bundle_source+srcat,sl);srcat+=4;
        for(unsigned j=0;j<64;j++)bundle_source[srcat++]=rowhash[j];
        set32(header,ol);
        ok=write_full(fd,header,4)&&transfer_object(-1,fd)&&REMOVE_FILE(object_payload_path)==0;objat+=4+ol;
    }
    if(S(close,fd,0,0)<0||!ok)return 0;
    role_source_path[0]=0; // CMS1 descriptor, not a raw source file.
    object_payload_path=object_bundle;
    emit_source_len=srcat;emit_object_len=objat;return 1;
}
// Exact-sized reads avoid the int-valued whole-file reader for wide
// snapshots. The frame is private until the native linker accepts it.
static int exact_fd(int fd,char *p,unsigned n) {
    while(n){unsigned chunk=n>65536u?65536u:n;long z=S(read,fd,p,chunk);if(z==-4)continue;if(z<=0)return 0;p+=z;n-=(unsigned)z;}
    return 1;
}
static int exact_eof(int fd) {
    char x;long z;do{z=S(read,fd,&x,1);}while(z==-4);return z==0;
}
// If record >= 0, compare the pinned source and stream the exact checked
// record bytes to the private frame. With record == -1, author the source.
static int transfer_source(int record,int out) {
    if(!*role_source_path){
        if(emit_source_len!=bundle_source_cap)return 0;
        unsigned at=0;
        while(at<emit_source_len){
            unsigned n=emit_source_len-at;
            if(n>sizeof record_chunk)n=sizeof record_chunk;
            if(record>=0&&(!exact_fd(record,record_chunk,n)||
               !same(bundle_source+at,record_chunk,n)))return 0;
            if(!write_full(out,record>=0?record_chunk:bundle_source+at,n))return 0;
            at+=n;
        }
        return 1;
    }
    int fd=regular(AT_FDCWD,role_source_path);if(fd<0)return 0;
    unsigned left=emit_source_len;int ok=1;
    while(left){
        unsigned n=left>sizeof source_chunk?sizeof source_chunk:left;
        if(!exact_fd(fd,source_chunk,n)||(record>=0&&
           (!exact_fd(record,record_chunk,n)||!same(source_chunk,record_chunk,n)))||
           !write_full(out,record>=0?record_chunk:source_chunk,n)){ok=0;break;}
        left-=n;
    }
    if(ok)ok=exact_eof(fd);
    if(S(close,fd,0,0)<0)ok=0;
    return ok;
}
// Compare or author one private object payload using bounded scratch.
// No emitted object or discovered member is copied to a fixed RAM cache.
static int transfer_object(int record,int out){
    if(!object_payload_path)return 0;
    int fd=regular(AT_FDCWD,object_payload_path);if(fd<0)return 0;
    unsigned left=emit_object_len;int ok=1;
    while(left){
        unsigned n=left>sizeof source_chunk?sizeof source_chunk:left;
        if(!exact_fd(fd,source_chunk,n)||(record>=0&&
           (!exact_fd(record,record_chunk,n)||!same(record_chunk,source_chunk,n)))||
           !write_full(out,record>=0?record_chunk:source_chunk,n)){ok=0;break;}
        left-=n;
    }
    if(ok)ok=exact_eof(fd);
    if(S(close,fd,0,0)<0)ok=0;
    return ok;
}
static int author_object(char **a,unsigned role,unsigned al) {
    static const char *names[]={"/app.cbl3","/stdlib.cbl3","/provider.cbl3"};
    static char *verbs[]={"--author-app","--author-stdlib","--author-provider"};
    if(!join(res_record[role-1],res,names[role-1]))return 0;
    char h[16]={'C','B','I','3'};
    set32(h+4,emit_source_len);set32(h+8,al);set32(h+12,emit_object_len);
    int fd=create(object_request);
    if(fd<0)return 0;
    int ok=write_full(fd,h,sizeof h)&&transfer_source(-1,fd)&&
        write_full(fd,object_abi,al)&&transfer_object(-1,fd);
    if(S(close,fd,0,0)<0||!ok||!input_from(regular(AT_FDCWD,object_request)))return 0;
    fd=create(res_record[role-1]);
    if(fd<0)return 0;
    char *cmd[]={a[8],verbs[role-1],0};
    ok=child(cmd,fd);
    if(S(close,fd,0,0)<0)ok=0;
    return ok&&REMOVE_FILE(object_request)==0;
}

// Both verified records and newly authored records must match actual emitter
// output. The final linker independently checks the ABI, hashes and ELF.
static int append_object(char **a,unsigned role,int frame,unsigned al_author) {
    if(!prepare_role(a,role)||(al_author&&!author_object(a,role,al_author)))return 0;
    const char *lock=al_author?res_record[role-1]:a[8+role];
    int fd=regular(AT_FDCWD,lock);if(fd<0)return 0;
    char h[cbl3_header],abi[abi_max];
    int ok=0;
    if(!exact_fd(fd,h,sizeof h)||!same(h,"CBL3",4)||
       le32(h+4)!=CAO_ELF_MACHINE||le32(h+8)!=role)goto done;
    unsigned sl=le32(h+12),al=le32(h+16),ol=le32(h+20);
    if(!sl||sl!=emit_source_len||!al||al>abi_max||ol<64||
       ol!=emit_object_len||(al_author&&al!=al_author))goto done;
    if(!write_full(frame,h,sizeof h)||!transfer_source(fd,frame)||
       !exact_fd(fd,abi,al)||(al_author&&!same(abi,object_abi,al))||
       !write_full(frame,abi,al))goto done;
    if(!transfer_object(fd,frame))goto done;
    ok=exact_eof(fd);
done:
    if(S(close,fd,0,0)<0)ok=0;
    if(object_payload_path&&REMOVE_FILE(object_payload_path))ok=0;
    object_payload_path=0;
    return ok;
}
static int link_objects(char **a,int author,int fresh) {
    unsigned long total=0;
    if(!join(object_workspace,stage,"/workspace")||!join(object_frame,stage,"/trio")||
       !join(object_emitter,stage,"/emit")||!join(object_bytes,stage,"/object")||
       !join(object_request,stage,"/request")||!join(object_bundle,stage,"/bundle")||
       !snapshot(regular(AT_FDCWD,a[6]),object_workspace,&total)||
       !input_from(S(openat,AT_FDCWD,"/dev/null",O_RDONLY)))return 0;
    int al=author?read_fixed(a[9],object_abi,sizeof object_abi):0;
    if(author&&(al<1||al>abi_max))return 0;
    // Resolve only in explicitly fresh mode and never rewrite caller locks.
    // Both modes then consume a plan from this private workspace snapshot.
    if(fresh) {
        char *w=read_table(AT_FDCWD,object_workspace,0,0);
        if(!w)return 0;
        char *head=row(&w);
        if(!eq(head,"CAO-WORKSPACE\t1")&&!eq(head,"CAO-OBJECT-WORKSPACE\t1"))return 0;
        char *resolve[]={a[7],a[2],a[4],a[5],object_workspace,res,0};
        if(!run_replay(resolve)||!ordered_roles())return 0;
    } else {
        char *cmd[]={a[2],"--locked",a[4],a[5],object_workspace,res_lock,res_plan,0};
        if(!ordered_roles()||!run_replay(cmd))return 0;
    }
    if(automatic_roles&&!classify_roles(a))return 0;
    int frame=create(object_frame);
    if(frame<0)return 0;
    int ready=1;
    for(unsigned role=1;role<=3&&ready;role++)ready=append_object(a,role,frame,al);
    if(S(close,frame,0,0)<0||!ready||!input_from(regular(AT_FDCWD,object_frame)))return 0;
    int fd=create(res_app);
    if(fd<0)return 0;
    char *link[]={a[8],0};
    int ok=child(link,fd)&&S(fchmod,fd,0700,0)==0;
    if(S(close,fd,0,0)<0)ok=0;
    if(!ok||read_fixed(res_app,object_compare,64)!=64)return 0;
    return (unsigned char)object_compare[16]==2 && !object_compare[17];
}
