// SPDX-License-Identifier: MIT
// Native managed object workspace: one explicit app source, independently
// discovered and verified obj-* source emitters, all in pinned lexical order.
static char managed_paths[8][4096],managed_locks[8][4096],managed_inputs[4][4096];
static char managed_tools[7][4096],managed_target[4096],managed_emitter[4096],managed_id[4096],managed_digest[4096];
static char managed_plan[5+25*65+10+1];
static char managed_arc_selector[4353],managed_arc_result[4096];
static char managed_libdir[4096],managed_dso_temp[4096],managed_dso_identity[4096];
static int managed_run_output(char **cmd,const char *path){
    int fd=create(path);
    if(fd<0)return 0;
    int ok=child(cmd,fd);
    return S(close,fd,0,0)==0&&ok;
}
static int managed_profile(const char *path){
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    char buf[23];int n=f_read(fd,buf,sizeof buf);S(close,fd,0,0);
    const char *h="CAO-OBJECT-WORKSPACE\t1\n";
    if(n!=23)return 0;
    for(int i=0;i<23;i++)if(buf[i]!=h[i])return 0;
    return 1;
}
static int managed_header(const char *path,int type){
    unsigned char h[64];
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    struct stat st;
    int ok=f_read(fd,h,sizeof h)==sizeof h&&S(fstat,fd,&st,0)==0&&
        st.st_size<=(type==3?0xffffff:32768)&&h[0]==127&&h[1]=='E'&&h[2]=='L'&&h[3]=='F'&&
        h[4]==2&&h[5]==1&&h[6]==1&&h[16]==type&&!h[17]&&h[18]==62&&!h[19];
    S(close,fd,0,0);return ok;
}
static long managed_build(long argc,char **a,int replay_mode){
    // SDK LINK_ROOT REGISTRY WORKSPACE OUT BIND ABI ABI_LOCK ENTRY
    // replay adds approved dependency lock and cohort record.
    if(argc!=(replay_mode?13:11)||!*a[10])return 1;
    for(int i=2;i<argc;i++)if(i!=10&&a[i][0]!='/')return 1;
    const char *const names[]={"/cao-workspace-replay","/cao-integrity","/cao",
        "/cao-workspace-range"};
    for(int i=0;i<4;i++)if(!join(managed_tools[i],a[2],names[i])||!sdk_executable(managed_tools[i]))return 1;
    if(!join(managed_tools[4],a[3],"/native-toolchain/experimental/linux-x64/cao-sha256")||
       !join(managed_tools[5],a[3],"/native-toolchain/experimental/linux-x64/cao-abi-envelope")||
       !join(sdk_paths[2],a[3],"/native-toolchain/experimental/linux-x64/cao-bound-schedule")||
       !join(managed_target,a[3],"/native-toolchain/linux-x64")||
       !join(managed_tools[6],a[3],"/native-toolchain/experimental/linux-x64/cao-bound-two")||
       !sdk_executable(managed_tools[4])||!sdk_executable(managed_tools[5])||!sdk_executable(managed_tools[6])||
       !sdk_executable(sdk_paths[2])||!set_stage(a[6]))return 1;
    int ok=0,count=0,owned=0;
    unsigned long total=0;
    if(!join(bundle,stage,"/build")||!join(fresh_lock,bundle,"/cao.resolved")||
       !join(fresh_plan,bundle,"/plan")||!join(bundle_csp,fresh_plan,"/build.csp")||
       !join(bundle_app,bundle,"/app")||!join(bundle_src,fresh_plan,"/000.cao")||
       !join(managed_emitter,stage,"/emit")||!join(managed_id,stage,"/abi.id")||
       !join(managed_digest,stage,"/abi.digest"))goto done;
    for(int i=0;i<4;i++){
        char name[]="/managed-0";name[9]='0'+i;
        if(!join(managed_inputs[i],stage,name)||
           !snapshot(regular(AT_FDCWD,a[i?6+i:5]),managed_inputs[i],&total))goto done;
    }
    if(!managed_profile(managed_inputs[0]))goto done;
    if(replay_mode){
        if(S(mkdir,bundle,0700,0))goto done;
        owned=1;
        if(!snapshot(regular(AT_FDCWD,a[11]),fresh_lock,&total))goto done;
        char *cmd[]={managed_tools[0],"--locked-objects",managed_tools[1],a[4],managed_inputs[0],fresh_lock,fresh_plan,0};
        if(!child(cmd,-1))goto done;
        approved_cohort=a[12];
    }else{
        char *cmd[]={managed_tools[3],"--objects",managed_tools[0],managed_tools[1],a[4],managed_inputs[0],bundle,0};
        if(!child(cmd,-1))goto done;
        owned=1;
    }
    int fd=regular(AT_FDCWD,bundle_csp);
    int n=fd<0?-1:f_read(fd,managed_plan,sizeof managed_plan);
    if(fd>=0)S(close,fd,0,0);
    if(n<5+2*65||n>(int)sizeof managed_plan-1)goto done;
    if(managed_plan[0]!='C'||managed_plan[1]!='S'||managed_plan[2]!='P'||managed_plan[3]!='1'||managed_plan[4]!='\n')goto done;
    int at=5;
    while(at+65<=n&&managed_plan[at]!='D'&&managed_plan[at]!='A'){
        if(managed_plan[at+64]!='\n')goto done;
        at+=65;
    }
    count=(at-5)/65-1;
    if(count<0||count>8)goto done;
    int dso_first=count+1;
    if(at<n&&managed_plan[at]=='A'){
        if(n-at<5+65||!selector_prefix(managed_plan+at,"ARC1\n"))goto done;
        at+=5;
        while(at+65<=n&&managed_plan[at]!='D'){
            if(managed_plan[at+64]!='\n'||++managed_arc_count>8)goto done;
            at+=65;
        }
        if(!managed_arc_count)goto done;
        dso_first+=managed_arc_count;
    }
    if(at<n){
        if(n-at<5+65||!selector_prefix(managed_plan+at,"DSO1\n")||(n-at-5)%65)goto done;
        managed_dso_count=(n-at-5)/65;
        if(managed_dso_count>8)goto done;
        for(int p=at+5;p<n;p+=65)if(managed_plan[p+64]!='\n')goto done;
    }
    if(!managed_arc_count&&count<2)goto done;
    // The verified plan holds one application followed by sorted object
    // emitters. Compile each verified source once and capture its actual bytes.
    char *digest_cmd[]={managed_tools[4],managed_target,managed_inputs[2],0};
    if(!managed_run_output(digest_cmd,managed_digest))goto done;
    fd=S(openat,AT_FDCWD,"/dev/null",O_RDWR|O_CLOEXEC);
    if(fd<0)goto done;
    char *id_cmd[]={managed_tools[5],managed_target,managed_inputs[2],managed_id,0};
    int ready=child(id_cmd,fd)&&S(dup2,fd,0,0)>=0;
    S(close,fd,0,0);
    if(!ready)goto done;
    if(managed_arc_count){
        char helper[4096];int pos=0;
        char explicit_paths[8][4096];char *cmd[13]={helper,managed_dso_count?"--closure-dynamic":count?"--closure-mixed":"--closure-auto",managed_arc_selector,stage};
        for(int i=0;i<count;i++){
            char leaf[]="/explicit-0.o",source[]="/000.cao";leaf[10]='0'+i;number_name(source+1,i+1);
            if(!join(explicit_paths[i],stage,leaf)||!join(snap,fresh_plan,source))goto done;
            char *compile[]={managed_tools[2],"linux-x64",snap,managed_emitter,0};
            char *emit[]={managed_emitter,0};
            if(!child(compile,-1)||!managed_run_output(emit,explicit_paths[i])||!managed_header(explicit_paths[i],1)||S(unlink,managed_emitter,0,0))goto done;
            cmd[4+i]=explicit_paths[i];
        }
        const char *prefix="ar-symbol:";
        while(*prefix)managed_arc_selector[pos++]=*prefix++;
        for(unsigned i=0;i<managed_arc_count;i++){
            char leaf[]="/arc-0.a",source[]="/000.cao";leaf[5]='0'+i;number_name(source+1,count+i+1);
            if(!join(managed_arc_paths[i],stage,leaf)||!join(snap,fresh_plan,source))goto done;
            char *compile[]={managed_tools[2],"linux-x64",snap,managed_emitter,0};
            char *emit[]={managed_emitter,0};
            if(!child(compile,-1)||!managed_run_output(emit,managed_arc_paths[i])||S(unlink,managed_emitter,0,0))goto done;
            if(i){if(pos>=4351)goto done;managed_arc_selector[pos++]='|';}
            for(const char *p=managed_arc_paths[i];*p;p++){
                if(pos>=4351||*p=='|'||*p==':')goto done;
                managed_arc_selector[pos++]=*p;
            }
        }
        if(pos>=4351)goto done;
        managed_arc_selector[pos++]=':';
        for(const char *p=a[10];*p;p++){if(pos>=4351)goto done;managed_arc_selector[pos++]=*p;}
        managed_arc_selector[pos]=0;
        if(!join(helper,a[3],"/native-toolchain/experimental/linux-x64/cao-archive")||!sdk_executable(helper)||
           !join(managed_arc_result,stage,"/arc-result"))goto done;
        if(!managed_run_output(cmd,managed_arc_result))goto done;
        fd=regular(AT_FDCWD,managed_arc_result);char digits[2];
        n=fd<0?-1:f_read(fd,digits,2);if(fd>=0)S(close,fd,0,0);
        if(n!=1||digits[0]<'2'||digits[0]>'8')goto done;
        count=digits[0]-'0';
    }
    for(int i=0;i<count;i++){
        char name[]="/object-0.o",lock[]="/object-0.lock",source[]="/000.cao";
        name[8]='0'+i;lock[8]='0'+i;number_name(source+1,i+1);
        if(managed_arc_count){
            char arc[]="/archive-0.o";arc[9]='0'+i;
            if(!join(managed_paths[i],stage,arc)||!join(managed_locks[i],stage,lock))goto done;
        }else{
        if(!join(managed_paths[i],stage,name)||!join(managed_locks[i],stage,lock)||!join(snap,fresh_plan,source))goto done;
        char *compile[]={managed_tools[2],"linux-x64",snap,managed_emitter,0};
        char *emit[]={managed_emitter,0};
        if(!child(compile,-1)||!managed_run_output(emit,managed_paths[i])||
           !managed_header(managed_paths[i],1)||S(unlink,managed_emitter,0,0))goto done;
        }
        if(!managed_header(managed_paths[i],1))goto done;
        char *lock_cmd[]={managed_tools[4],managed_target,managed_paths[i],"--emit-object-lock",managed_id,managed_digest,0};
        if(!managed_run_output(lock_cmd,managed_locks[i]))goto done;
    }
    if(managed_dso_count){
        if(!join(managed_libdir,bundle,"/lib")||S(mkdir,managed_libdir,0700,0)||
           !join(managed_dso_identity,stage,"/soname"))goto done;
        for(unsigned i=0;i<managed_dso_count;i++){
            char leaf[]="/dso-0.so",source[]="/000.cao";leaf[5]='0'+i;number_name(source+1,dso_first+i);
            if(!join(managed_dso_temp,stage,leaf)||!join(snap,fresh_plan,source))goto done;
            char *compile[]={managed_tools[2],"linux-x64",snap,managed_emitter,0};
            char *emit[]={managed_emitter,0};
            if(!child(compile,-1)||!managed_run_output(emit,managed_dso_temp)||
               !managed_header(managed_dso_temp,3)||S(unlink,managed_emitter,0,0))goto done;
            char *identity[]={managed_tools[6],"--dso-identity",managed_dso_temp,0};
            if(!managed_run_output(identity,managed_dso_identity))goto done;
            int fd=regular(AT_FDCWD,managed_dso_identity);
            int n=fd<0?-1:f_read(fd,managed_dso_names[i],128);
            if(fd>=0)S(close,fd,0,0);
            if(S(unlink,managed_dso_identity,0,0)||n<=0||n>=128)goto done;
            managed_dso_names[i][n]=0;
            char local[129]="/";
            for(int j=0;j<n;j++){
                char c=managed_dso_names[i][j];
                if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||(j&&(c=='.'||c=='-'))))goto done;
                local[j+1]=c;
            }
            local[n+1]=0;
            if(!join(managed_dso_paths[i],managed_libdir,local)||
               sc(__NR_renameat2,AT_FDCWD,(long)managed_dso_temp,AT_FDCWD,(long)managed_dso_paths[i],1)){
                managed_dso_paths[i][0]=0;goto done;
            }
            managed_dso_temp[0]=0;
        }
    }
    // Reuse the existing ordered cohort record, covering all inputs and the
    // exact emitted object/lock snapshots, before consuming them.
    char *args[33]={0};
    args[4]=managed_tools[1];args[6]=managed_inputs[0];args[7]=fresh_lock;args[9]=a[3];
    args[11]=managed_inputs[1];args[12]=managed_inputs[2];args[13]=managed_inputs[3];
    for(int i=0;i<count;i++){args[14+2*i]=managed_paths[i];args[15+2*i]=managed_locks[i];}
    args[14+2*count]=a[10];
    cohort_mode=replay_mode?2:1;
    if(!cohort_prepare(15+2*count,args,count))goto done;
    char *link[50]={sdk_paths[2],"--native-bound-many",a[3],bundle_app,bundle_src};
    for(int i=11;i<15+2*count;i++)link[i-6]=args[i];
    int end=9+2*count;
    for(unsigned i=0;i<managed_dso_count;i++){
        link[end++]="--shared-pin";
        link[end++]=managed_dso_paths[i];link[end++]=managed_dso_hashes[i];
    }
    if(!child(link,-1)||!cohort_publish(bundle)||
       sc(__NR_renameat2,AT_FDCWD,(long)bundle,AT_FDCWD,(long)a[6],1))goto done;
    ok=1;
done:
    if(!ok&&owned){
        for(int i=0;i<25;i++){
            char name[]="/000.cao";number_name(name+1,i);
            if(join(snap,fresh_plan,name))S(unlink,snap,0,0);
        }
        S(unlink,bundle_csp,0,0);S(rmdir,fresh_plan,0,0);
        for(unsigned i=0;i<managed_dso_count;i++)if(*managed_dso_paths[i])S(unlink,managed_dso_paths[i],0,0);
        if(*managed_libdir)S(rmdir,managed_libdir,0,0);
        S(unlink,bundle_app,0,0);S(unlink,fresh_lock,0,0);
        if(*cohort_published)S(unlink,cohort_published,0,0);
        S(rmdir,bundle,0,0);
    }
    for(int i=0;i<4;i++)if(*managed_inputs[i])S(unlink,managed_inputs[i],0,0);
    for(int i=0;i<8;i++){
        if(*managed_paths[i])S(unlink,managed_paths[i],0,0);
        if(*managed_locks[i])S(unlink,managed_locks[i],0,0);
    }
    if(managed_arc_count){
        for(unsigned i=0;i<managed_arc_count;i++)if(*managed_arc_paths[i])S(unlink,managed_arc_paths[i],0,0);
        for(int i=0;i<8;i++){char arc[]="/archive-0.o",obj[]="/explicit-0.o";arc[9]=obj[10]='0'+i;if(join(snap,stage,arc))S(unlink,snap,0,0);if(join(snap,stage,obj))S(unlink,snap,0,0);}
        if(*managed_arc_result)S(unlink,managed_arc_result,0,0);
    }
    if(*managed_dso_temp)S(unlink,managed_dso_temp,0,0);
    if(*managed_dso_identity)S(unlink,managed_dso_identity,0,0);
    if(*managed_emitter)S(unlink,managed_emitter,0,0);
    if(*managed_id)S(unlink,managed_id,0,0);
    if(*managed_digest)S(unlink,managed_digest,0,0);
    if(cohort_mode)cohort_cleanup();
    S(rmdir,stage,0,0);return !ok;
}
