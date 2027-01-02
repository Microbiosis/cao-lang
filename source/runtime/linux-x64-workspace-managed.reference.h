// SPDX-License-Identifier: MIT
// Native managed object workspace: one explicit app source, independently
// discovered and verified obj-* source emitters, all in pinned lexical order.
static char (*managed_paths)[4096],(*managed_locks)[4096],managed_inputs[4][4096];
static char managed_tools[7][4096],managed_target[4096],managed_emitter[4096],managed_id[4096],managed_digest[4096];
static char *managed_plan;
static char managed_arc_result[4096];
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
        // Both ELF outputs use the same SHA-256 length boundary as the bound driver.
        // Identity and link stages independently validate the actual ELF bytes.
        st.st_size>=(long)sizeof h&&
        (unsigned long)st.st_size<=(1UL<<61)-1&&h[0]==127&&h[1]=='E'&&h[2]=='L'&&h[3]=='F'&&
        h[4]==2&&h[5]==1&&h[6]==1&&h[16]==type&&!h[17]&&h[18]==62&&!h[19];
    S(close,fd,0,0);return ok;
}
// Decimal names retain the existing 0..7 spelling and support larger cohorts.
static void managed_name(char *name,const char *prefix,unsigned index,const char *suffix){
    while(*prefix)*name++=*prefix++;
    name+=decimal(name,index);
    while((*name++=*suffix++)){}
}
static int managed_read_plan(void){
    int fd=regular(AT_FDCWD,bundle_csp);
    if(fd<0)return -1;
    struct stat st;int n=-1;char extra;
    if(S(fstat,fd,&st,0)==0&&st.st_size>=5+2*65&&st.st_size<0x7fffffffL){
        managed_plan=memory((unsigned long)st.st_size+1);
        if(managed_plan&&f_read(fd,managed_plan,(unsigned long)st.st_size)==st.st_size&&
           f_read(fd,&extra,1)==0)n=(int)st.st_size;
    }
    S(close,fd,0,0);return n;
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
    unsigned long plan_rows=0,object_slots=0,args_slots=0,link_slots=0;
    char **args=0,**link=0,**arc_cmd=0;
    char (*explicit_paths)[4096]=0;
    unsigned long explicit_slots=0,arc_slots=0,arc_args=0,archive_selected=0;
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
    int fd;
    int n=managed_read_plan();
    if(n>=5)plan_rows=(unsigned long)(n-5)/65;
    if(n<0)goto done;
    if(managed_plan[0]!='C'||managed_plan[1]!='S'||managed_plan[2]!='P'||managed_plan[3]!='1'||managed_plan[4]!='\n')goto done;
    int at=5;
    while(n-at>=65&&managed_plan[at]!='D'&&managed_plan[at]!='A'){
        if(managed_plan[at+64]!='\n')goto done;
        at+=65;
    }
    count=(at-5)/65-1;
    if(count<0)goto done;
    int dso_first=count+1;
    if(at<n&&managed_plan[at]=='A'){
        if(n-at<5+65||!selector_prefix(managed_plan+at,"ARC1\n"))goto done;
        at+=5;
        while(n-at>=65&&managed_plan[at]!='D'){
            if(managed_plan[at+64]!='\n')goto done;
            managed_arc_count++;
            at+=65;
        }
        if(!managed_arc_count)goto done;
        dso_first+=managed_arc_count;
    }
    if(at<n){
        if(n-at<5+65||!selector_prefix(managed_plan+at,"DSO1\n")||(n-at-5)%65)goto done;
        managed_dso_count=(n-at-5)/65;
        managed_dso_names=memory((unsigned long)managed_dso_count*sizeof(*managed_dso_names));
        managed_dso_paths=memory((unsigned long)managed_dso_count*sizeof(*managed_dso_paths));
        managed_dso_hashes=memory((unsigned long)managed_dso_count*sizeof(*managed_dso_hashes));
        if(!managed_dso_names||!managed_dso_paths||!managed_dso_hashes)goto done;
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
        char helper[4096],explicit_count_text[21];
        explicit_slots=(unsigned long)count;arc_slots=managed_arc_count;
        if(explicit_slots>~0UL/sizeof(*explicit_paths)||arc_slots>~0UL/sizeof(*managed_arc_paths))goto done;
        if(explicit_slots){explicit_paths=memory(explicit_slots*sizeof(*explicit_paths));if(!explicit_paths)goto done;}
        managed_arc_paths=memory(arc_slots*sizeof(*managed_arc_paths));
        arc_args=6+explicit_slots+arc_slots;
        arc_cmd=arguments(arc_args);
        if(!managed_arc_paths||!arc_cmd)goto done;
        decimal(explicit_count_text,explicit_slots);
        arc_cmd[0]=helper;arc_cmd[1]=managed_dso_count?"--closure-dynamic-list":"--closure-static-list";
        arc_cmd[2]=a[10];arc_cmd[3]=stage;arc_cmd[4]=explicit_count_text;
        for(int i=0;i<count;i++){
            char leaf[32],source[CSP_NAME_BYTES];managed_name(leaf,"/explicit-",i,".o");csp_name(source,(unsigned long)i+1,1);
            if(!join(explicit_paths[i],stage,leaf)||!join(snap,fresh_plan,source))goto done;
            char *compile[]={managed_tools[2],"linux-x64",snap,managed_emitter,0};
            char *emit[]={managed_emitter,0};
            if(!child(compile,-1)||!managed_run_output(emit,explicit_paths[i])||!managed_header(explicit_paths[i],1)||S(unlink,managed_emitter,0,0))goto done;
            arc_cmd[5+i]=explicit_paths[i];
        }
        for(unsigned i=0;i<managed_arc_count;i++){
            char leaf[32],source[CSP_NAME_BYTES];managed_name(leaf,"/arc-",i,".a");csp_name(source,(unsigned long)count+i+1,1);
            if(!join(managed_arc_paths[i],stage,leaf)||!join(snap,fresh_plan,source))goto done;
            char *compile[]={managed_tools[2],"linux-x64",snap,managed_emitter,0};
            char *emit[]={managed_emitter,0};
            if(!child(compile,-1)||!managed_run_output(emit,managed_arc_paths[i])||S(unlink,managed_emitter,0,0))goto done;
            arc_cmd[5+count+i]=managed_arc_paths[i];
        }
        if(!join(helper,a[3],"/native-toolchain/experimental/linux-x64/cao-archive")||!sdk_executable(helper)||
           !join(managed_arc_result,stage,"/arc-result"))goto done;
        if(!managed_run_output(arc_cmd,managed_arc_result))goto done;
        fd=regular(AT_FDCWD,managed_arc_result);char digits[11];
        n=fd<0?-1:f_read(fd,digits,sizeof digits);if(fd>=0)S(close,fd,0,0);
        if(n<1||n>10||digits[0]=='0')goto done;
        unsigned long selected=0;
        for(int i=0;i<n;i++){if(digits[i]<'0'||digits[i]>'9'||selected>(0x7fffffffUL-(digits[i]-'0'))/10)goto done;selected=selected*10+digits[i]-'0';}
        archive_selected=selected;
        if(selected<2||selected>(0x7fffffffUL-32)/2)goto done;
        count=(int)selected;
    }
    if((unsigned long)count>(0x7fffffffUL-32)/2)goto done;
    object_slots=(unsigned long)count;
    if(object_slots>~0UL/sizeof(*managed_paths))goto done;
    managed_paths=memory(object_slots*sizeof(*managed_paths));
    managed_locks=memory(object_slots*sizeof(*managed_locks));
    if(!managed_paths||!managed_locks)goto done;
    for(int i=0;i<count;i++){
        char name[32],lock[32],source[CSP_NAME_BYTES];
        managed_name(name,"/object-",(unsigned)i,".o");
        managed_name(lock,"/object-",(unsigned)i,".lock");
        csp_name(source,(unsigned long)i+1,1);
        if(managed_arc_count){
            char arc[32];managed_name(arc,"/archive-",i,".o");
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
            char leaf[32],source[CSP_NAME_BYTES];managed_name(leaf,"/dso-",i,".so");csp_name(source,(unsigned long)dso_first+i,1);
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
    // argv and cohort record use the actual number of compiled providers.
    args_slots=16+2*(unsigned long)count;
    link_slots=10+2*(unsigned long)count+3*(unsigned long)managed_dso_count;
    if(args_slots>0x7fffffffUL||link_slots>0x7fffffffUL)goto done;
    args=arguments(args_slots);link=arguments(link_slots);
    if(!args||!link)goto done;
    args[4]=managed_tools[1];args[6]=managed_inputs[0];args[7]=fresh_lock;args[9]=a[3];
    args[11]=managed_inputs[1];args[12]=managed_inputs[2];args[13]=managed_inputs[3];
    for(int i=0;i<count;i++){args[14+2*i]=managed_paths[i];args[15+2*i]=managed_locks[i];}
    args[14+2*count]=a[10];
    cohort_mode=replay_mode?2:1;
    if(!cohort_prepare(15+2*count,args,count))goto done;
    link[0]=sdk_paths[2];link[1]="--native-bound-many";link[2]=a[3];link[3]=bundle_app;link[4]=bundle_src;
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
        if(!plan_rows){
            int f=regular(AT_FDCWD,bundle_csp);struct stat st;
            if(f>=0){
                if(S(fstat,f,&st,0)==0&&st.st_size>=5){
                    // At most two five-byte group headers; floor division gives row count.
                    plan_rows=((unsigned long)st.st_size-5)/65;
                }
                S(close,f,0,0);
            }
        }
        for(unsigned long i=0;i<plan_rows;i++){
            char name[CSP_NAME_BYTES];csp_name(name,i,1);
            if(join(snap,fresh_plan,name))S(unlink,snap,0,0);
        }
        S(unlink,bundle_csp,0,0);S(rmdir,fresh_plan,0,0);
        for(unsigned i=0;i<managed_dso_count;i++)if(managed_dso_paths&&*managed_dso_paths[i])S(unlink,managed_dso_paths[i],0,0);
        if(*managed_libdir)S(rmdir,managed_libdir,0,0);
        S(unlink,bundle_app,0,0);S(unlink,fresh_lock,0,0);
        if(*cohort_published)S(unlink,cohort_published,0,0);
        S(rmdir,bundle,0,0);
    }
    for(int i=0;i<4;i++)if(*managed_inputs[i])S(unlink,managed_inputs[i],0,0);
    for(unsigned long i=0;i<object_slots;i++){
        if(managed_paths&&*managed_paths[i])S(unlink,managed_paths[i],0,0);
        if(managed_locks&&*managed_locks[i])S(unlink,managed_locks[i],0,0);
    }
    if(managed_arc_count){
        for(unsigned long i=0;i<arc_slots;i++)if(managed_arc_paths&&*managed_arc_paths[i])S(unlink,managed_arc_paths[i],0,0);
        for(unsigned long i=0;i<explicit_slots;i++)if(explicit_paths&&*explicit_paths[i])S(unlink,explicit_paths[i],0,0);
        for(unsigned long i=0;i<archive_selected;i++){char leaf[32];managed_name(leaf,"/archive-",(unsigned)i,".o");if(join(snap,stage,leaf))S(unlink,snap,0,0);}
        if(*managed_arc_result)S(unlink,managed_arc_result,0,0);
    }
    if(arc_cmd)S(munmap,arc_cmd,arc_args*sizeof(char*),0);
    if(explicit_paths)S(munmap,explicit_paths,explicit_slots*sizeof(*explicit_paths),0);
    if(managed_arc_paths)S(munmap,managed_arc_paths,arc_slots*sizeof(*managed_arc_paths),0);
    if(managed_dso_names)S(munmap,managed_dso_names,(unsigned long)managed_dso_count*sizeof(*managed_dso_names),0);
    if(managed_dso_paths)S(munmap,managed_dso_paths,(unsigned long)managed_dso_count*sizeof(*managed_dso_paths),0);
    if(managed_dso_hashes)S(munmap,managed_dso_hashes,(unsigned long)managed_dso_count*sizeof(*managed_dso_hashes),0);
    if(*managed_dso_temp)S(unlink,managed_dso_temp,0,0);
    if(*managed_dso_identity)S(unlink,managed_dso_identity,0,0);
    if(*managed_emitter)S(unlink,managed_emitter,0,0);
    if(*managed_id)S(unlink,managed_id,0,0);
    if(*managed_digest)S(unlink,managed_digest,0,0);
    if(args)S(munmap,args,args_slots*sizeof(char*),0);
    if(link)S(munmap,link,link_slots*sizeof(char*),0);
    if(managed_paths)S(munmap,managed_paths,object_slots*sizeof(*managed_paths),0);
    if(managed_locks)S(munmap,managed_locks,object_slots*sizeof(*managed_locks),0);
    if(cohort_mode)cohort_cleanup();
    S(rmdir,stage,0,0);return !ok;
}
