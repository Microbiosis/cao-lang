// SPDX-License-Identifier: MIT
// Included by the ARM/RV bundle dispatcher. Keep private object-build
// intermediates outside the directory that can be published.

#include "linux-armrv-object-limits.reference.h"
static char object_workspace[4096],object_frame[4096],object_emitter[4096],object_bytes[4096],object_request[4096];
enum { cbl3_header=216, source_max=65536, abi_max=4096, object_max=65536 };
static char object_record[cbl3_header+source_max+abi_max+object_max+1];
static char object_compare[65537],object_abi[abi_max+1],object_source[source_max+1];
static char bundle_bytes[object_max+1],bundle_source[8+(CAO_ARM_RV_MAX_OBJECTS-2)*(4+64)],bundle_plan[5+CAO_ARM_RV_MAX_OBJECTS*65+1];
static unsigned ordered_count,emit_source_len,emit_object_len;
static int automatic_roles;
static unsigned role_order[CAO_ARM_RV_MAX_OBJECTS],cache_len[CAO_ARM_RV_MAX_OBJECTS];
static char object_cache[CAO_ARM_RV_MAX_OBJECTS][object_max+1];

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
    char *w=read_rows(AT_FDCWD,object_workspace,workspace_rows,sizeof workspace_rows);
    char *l=read_rows(AT_FDCWD,res_lock,lock_rows,sizeof lock_rows);
    if(!w||!l)return 0;
    char *head=row(&w),*fields[6],*names[CAO_ARM_RV_MAX_OBJECTS],*entries[CAO_ARM_RV_MAX_OBJECTS];
    int discovery=eq(head,"CAO-OBJECT-WORKSPACE\t1");
    if(!discovery&&!eq(head,"CAO-WORKSPACE\t1"))return 0;
    unsigned uses=0;
    while(*w){
        char *line=row(&w);
        if(same(line,"require\t",8)){
            if(!columns(line,fields,3)||!word(fields[1],0))return 0;
        }else{
            if(uses==CAO_ARM_RV_MAX_OBJECTS||!columns(line,fields,4)||!eq(fields[0],"use")||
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
        if(uses==CAO_ARM_RV_MAX_OBJECTS||!columns(row(&l),fields,6)||!eq(fields[0],"use")||
           !word(fields[1],0)||!eq(fields[3],"fragment")||!word(fields[4],0)||
           !same(fields[4],"obj-",4)||!fields[4][4]||!hex64(fields[5]))return 0;
        for(unsigned i=0;i<uses;i++)if(eq(names[i],fields[1])&&eq(entries[i],fields[4]))return 0;
        names[uses]=fields[1];entries[uses++]=fields[4];
    }
    if(*l||uses<3)return 0;
    ordered_count=uses;for(unsigned i=0;i<uses;i++)role_order[i]=i+1;return 1;
}
static int input_from(int fd) {
    if(fd<0)return 0;
    if(!fd)return S(fcntl,fd,F_SETFD,0)>=0;
    int ok=S(dup3,fd,0,0)>=0;
    S(close,fd,0,0);
    return ok;
}
static void clean_object_stage(void) {
    if(*object_workspace)REMOVE_FILE(object_workspace);
    if(*object_frame)REMOVE_FILE(object_frame);
    if(*object_emitter)REMOVE_FILE(object_emitter);
    if(*object_bytes)REMOVE_FILE(object_bytes);
    if(*object_request)REMOVE_FILE(object_request);
}

static int emit_object(char **a,unsigned role) {
    char name[]="/000.cao";
    number_name(name+1,role-1);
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
// Classify the private, verified ELF outputs through the same native parser
// which will authorize and link them. No package names encode the ABI role.
// Cache each discovered output exactly once; only the application remains
// explicit. Supplemental objects retain their canonical lock order.
static int classify_roles(char **a){
    unsigned extra=3;
    role_order[1]=role_order[2]=0;
    for(unsigned r=2;r<=ordered_count;r++){
        if(!emit_object(a,r))return 0;
        int n=read_fixed(object_bytes,object_cache[r-1],sizeof object_cache[r-1]);
        if(n<64||n>object_max||!input_from(regular(AT_FDCWD,object_bytes)))return 0;
        cache_len[r-1]=(unsigned)n;
        int fd=create(object_request);
        if(fd<0)return 0;
        char *cmd[]={a[8],"--classify",0};
        int ok=child(cmd,fd);
        if(S(close,fd,0,0)<0)ok=0;
        unsigned char code[2];
        if(!ok||read_fixed(object_request,code,sizeof code)!=1||
           REMOVE_FILE(object_request)||REMOVE_FILE(object_emitter)||REMOVE_FILE(object_bytes))return 0;
        if(code[0]==2||code[0]==3){
            unsigned at=code[0]-1;
            if(role_order[at])return 0;
            role_order[at]=r;
        }else if(code[0]==4&&extra<ordered_count)role_order[extra++]=r;
        else return 0;
    }
    return role_order[1]&&role_order[2]&&extra==ordered_count;
}
// A bundled provider pins each exact private source via CSP1 and its
// U32 byte length in CMS1. It does not embed that source in CBL3. Avoid
// reading it into the unbundled raw-source buffer solely to obtain a length.
static unsigned role_source_length(const char *path,int metadata_only) {
    if(!metadata_only){
        int n=read_fixed(path,object_source,sizeof object_source);
        return n>0&&n<=source_max?(unsigned)n:0;
    }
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
        char name[]="/000.cao";number_name(name+1,role-1);
        if(!join(snap,res_plan,name))return 0;
        unsigned sl=role_source_length(snap,metadata_only);
        unsigned ol=cache_len[role-1];
        if(!sl||ol<64||ol>object_max)return 0;
        for(unsigned j=0;j<ol;j++)object_compare[j]=object_cache[role-1][j];
        emit_source_len=(unsigned)sl;emit_object_len=ol;return 1;
    }
    if(!emit_object(a,role))return 0;
    unsigned sl=role_source_length(snap,metadata_only);
    int ol=read_fixed(object_bytes,object_compare,sizeof object_compare);
    if(!sl||ol<64||ol>object_max)return 0;
    emit_source_len=(unsigned)sl;emit_object_len=(unsigned)ol;
    return REMOVE_FILE(object_emitter)==0&&REMOVE_FILE(object_bytes)==0;
}
static void set32(char *p,unsigned x) {
    for(unsigned i=0;i<4;i++)p[i]=x>>(8*i);
}
/* The replay plan pins every independently resolved package fragment.
   For a multi-provider bundle, record the ordered source lengths and the
   exact verified CSP1 SHA-256 rows, then generate CMR1 directly from the
   per-fragment compiler outputs. No synthetic emitter or external packer. */
static int prepare_role(char **a,unsigned role) {
    if(role!=3||ordered_count==3)return load_role_object(a,role,0);
    int pn=read_fixed(res_csp,bundle_plan,sizeof bundle_plan);
    if(pn!=(int)(5+65*ordered_count)||!same(bundle_plan,"CSP1\n",5))return 0;
    unsigned count=ordered_count-2,srcat=8,objat=8;
    for(unsigned j=0;j<4;j++){bundle_source[j]="CMS1"[j];bundle_bytes[j]="CMR1"[j];}
    set32(bundle_source+4,count);set32(bundle_bytes+4,count);
    for(unsigned r=3;r<=ordered_count;r++){
        char *rowhash=bundle_plan+5+65*(role_order[r-1]-1);
        if(rowhash[64]!='\n')return 0;
        for(unsigned j=0;j<64;j++)if(!((rowhash[j]>='0'&&rowhash[j]<='9')||(rowhash[j]>='a'&&rowhash[j]<='f')))return 0;
        if(!load_role_object(a,r,1))return 0;
        unsigned sl=emit_source_len,ol=emit_object_len;
        if(objat>object_max-4||ol>object_max-objat-4||(!same(object_compare,"\177ELF\2\1\1",7)&&!(r>3&&ol>=8&&same(object_compare,"!<arch>\n",8))))return 0;
        set32(bundle_source+srcat,(unsigned)sl);srcat+=4;
        for(unsigned j=0;j<64;j++)bundle_source[srcat++]=rowhash[j];
        set32(bundle_bytes+objat,(unsigned)ol);objat+=4;
        for(unsigned j=0;j<ol;j++)bundle_bytes[objat++]=object_compare[j];
    }
    for(unsigned j=0;j<srcat;j++)object_source[j]=bundle_source[j];
    for(unsigned j=0;j<objat;j++)object_compare[j]=bundle_bytes[j];
    emit_source_len=srcat;emit_object_len=objat;return 1;
}
static int author_object(char **a,unsigned role,unsigned al) {
    static const char *names[]={"/app.cbl3","/stdlib.cbl3","/provider.cbl3"};
    static char *verbs[]={"--author-app","--author-stdlib","--author-provider"};
    if(!join(res_record[role-1],res,names[role-1]))return 0;
    char h[16]={'C','B','I','3'};
    set32(h+4,emit_source_len);set32(h+8,al);set32(h+12,emit_object_len);
    int fd=create(object_request);
    if(fd<0)return 0;
    int ok=write_full(fd,h,sizeof h)&&write_full(fd,object_source,emit_source_len)&&
        write_full(fd,object_abi,al)&&write_full(fd,object_compare,emit_object_len);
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
    int n=read_fixed(lock,object_record,sizeof object_record);
    if(n<cbl3_header||!same(object_record,"CBL3",4)||
       le32(object_record+4)!=CAO_ELF_MACHINE||le32(object_record+8)!=role)return 0;
    unsigned sl=le32(object_record+12),al=le32(object_record+16),ol=le32(object_record+20);
    if(!sl||sl>source_max||!al||al>abi_max||ol<64||ol>object_max||
       (unsigned)n!=cbl3_header+sl+al+ol||
       (al_author&&(al!=al_author||!same(object_abi,object_record+cbl3_header+sl,al))))return 0;
    if(emit_source_len!=sl||emit_object_len!=ol||
       !same(object_source,object_record+cbl3_header,sl)||
       !same(object_compare,object_record+cbl3_header+sl+al,ol))return 0;
    return write_full(frame,object_record,n);
}
static int link_objects(char **a,int author,int fresh) {
    unsigned long total=0;
    if(!join(object_workspace,stage,"/workspace")||!join(object_frame,stage,"/trio")||
       !join(object_emitter,stage,"/emit")||!join(object_bytes,stage,"/object")||
       !join(object_request,stage,"/request")||
       !snapshot(regular(AT_FDCWD,a[6]),object_workspace,&total)||total>65536||
       !input_from(S(openat,AT_FDCWD,"/dev/null",O_RDONLY)))return 0;
    int al=author?read_fixed(a[9],object_abi,sizeof object_abi):0;
    if(author&&(al<1||al>abi_max))return 0;
    // Resolve only in explicitly fresh mode and never rewrite caller locks.
    // Both modes then consume a plan from this private workspace snapshot.
    if(fresh) {
        char *w=read_rows(AT_FDCWD,object_workspace,workspace_rows,sizeof workspace_rows);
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
