// SPDX-License-Identifier: MIT
// Host process/file bootstrap. No compiler, shell, or tools from PATH on the build path.
#define _XOPEN_SOURCE 700
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include "../../stdlib/native/include/cao-image.h"
#include "../../stdlib/link/src/cao-lex-wire.h"

enum { LIMIT=8192 };
static int path(char dst[LIMIT],const char *root,const char *leaf) {
    int n=snprintf(dst,LIMIT,"%s/%s",root,leaf);
    return n>0&&n<LIMIT;
}
static int step(const char *label,char *const args[],const char *input,const char *output) {
    int in=-1,out=-1;
    if(input&&(in=open(input,O_RDONLY|O_CLOEXEC))<0)goto fail;
    if(output&&(out=open(output,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600))<0)goto fail;
    pid_t child=fork();
    if(child<0)goto fail;
    if(child==0){
        if((in>=0&&dup2(in,STDIN_FILENO)<0)||(out>=0&&dup2(out,STDOUT_FILENO)<0))_exit(125);
        if(in>=0&&in!=STDIN_FILENO)close(in);
        if(out>=0&&out!=STDOUT_FILENO)close(out);
        if(in==STDIN_FILENO&&fcntl(in,F_SETFD,0)<0)_exit(125);
        if(out==STDOUT_FILENO&&fcntl(out,F_SETFD,0)<0)_exit(125);
        char *const env[]={"PATH=/nonexistent","LC_ALL=C",NULL};
        execve(args[0],args,env);_exit(126);
    }
    if(in>=0)close(in);
    if(out>=0)close(out);
    int status=0;pid_t got;
    do got=waitpid(child,&status,0);while(got<0&&errno==EINTR);
    if(got==child&&WIFEXITED(status)&&WEXITSTATUS(status)==0)return 1;
    fprintf(stderr,"cao-native-build: %s failed\n",label);return 0;
fail:
    if(in>=0)close(in);
    if(out>=0)close(out);
    fprintf(stderr,"cao-native-build: cannot start %s: %s\n",label,strerror(errno));return 0;
}
/* Only role paths cross the host boundary. The Cao scheduler owns the
 * execution DAG, modes, argument vectors and file redirections. */
static int write_role_frame(const char *path_name,const char *magic,const char *const *roles,unsigned count,int provider){
    FILE *f=fopen(path_name,"wbx");
    if(!f)return 0;
    int ok=fwrite(magic,1,4,f)==4&&fputc(provider?1:0,f)!=EOF;
    for(unsigned j=0;ok&&j<count;++j){
        if(!roles[j]||!*roles[j]){ok=0;break;}
        const size_t n=strlen(roles[j])+1u;
        ok=fwrite(roles[j],1,n,f)==n;
    }
    if(ok)ok=fputc(0xa7,f)!=EOF;
    if(fclose(f))ok=0;
    return ok;
}
static int verify_frame(const char *name,size_t size,int marker) {
    FILE *f=fopen(name,"rb");
    if(!f)return 0;
    int good=fseek(f,0,SEEK_END)==0&&ftell(f)==(long)size&&
        fseek(f,-1,SEEK_END)==0&&fgetc(f)==marker;
    if(fclose(f))return 0;
    return good;
}
// Forward the object's first 64 bytes, with an explicit end marker.
static int object_header_frame(const char *name,const char *out) {
    unsigned char header[65];
    FILE *in=fopen(name,"rb");
    if(!in)return 0;
    int ok=fread(header,1,64,in)==64&&!ferror(in);
    if(fclose(in))ok=0;
    if(!ok)return 0;
    header[64]=0xa5;
    FILE *f=fopen(out,"wbx");
    if(!f)return 0;
    ok=fwrite(header,1,sizeof header,f)==sizeof header;
    if(fclose(f))ok=0;
    return ok;
}
/* Slice the actual section table using metadata from the Cao header reader.
 * This bridge copies each 64-byte row unchanged; only Cao decodes its fields. */
static int section_table_frame(const char *name,const char *header,const char *out,size_t *count) {
    unsigned char h[7],row[CAO_PROVIDER_SECTION_BYTES];
    FILE *meta=fopen(header,"rb");
    if(!meta)return 0;
    int ok=fread(h,1,sizeof h,meta)==sizeof h&&h[6]==0xa8&&fgetc(meta)==EOF&&!ferror(meta);
    if(fclose(meta))ok=0;
    if(!ok)return 0;
    const size_t at=(size_t)h[0]|((size_t)h[1]<<8)|((size_t)h[2]<<16);
    const size_t n=cao_image_u16(h+3);
    if(at<64||n<4||n>CAO_PROVIDER_SECTION_LIMIT||!h[5]||h[5]>=n)return 0;
    FILE *in=fopen(name,"rb");
    if(!in)return 0;
    struct stat st;
    ok=!fstat(fileno(in),&st)&&S_ISREG(st.st_mode)&&st.st_size>=0&&
       st.st_size<=CAO_IMAGE_SLOT&&at<=(size_t)st.st_size&&
       n*CAO_PROVIDER_SECTION_BYTES<=(size_t)st.st_size-at&&!fseek(in,(long)at,SEEK_SET);
    FILE *f=ok?fopen(out,"wbx"):NULL;
    if(!f){fclose(in);return 0;}
    for(size_t i=0;ok&&i<n;i++)
        ok=fread(row,1,sizeof row,in)==sizeof row&&fputc(0xa5,f)!=EOF&&fwrite(row,1,sizeof row,f)==sizeof row;
    if(ok)ok=fputc(0xa6,f)!=EOF;
    if(fclose(f))ok=0;
    if(fclose(in))ok=0;
    if(ok)*count=n;
    return ok;
}
/* Stage raw Elf64_Sym rows selected by the verified section metadata.
 * Do not read the actual symbol fields here. */
static uint64_t object_frame_u64(const unsigned char *p) {
    return cao_image_u32(p)|((uint64_t)cao_image_u32(p+4)<<32);
}
static int symbol_table_frame(const char *name,const char *sections,size_t section_count,
                              const char *out,size_t *count) {
    unsigned char se[CAO_PROVIDER_SECTION_RECORD],row[CAO_PROVIDER_SYMBOL_BYTES];
    FILE *meta=fopen(sections,"rb");
    if(!meta)return 0;
    uint64_t off=0,len=0;
    int ok=section_count>=4&&section_count<=CAO_PROVIDER_SECTION_LIMIT,found=0;
    for(size_t i=0;ok&&i<section_count;++i){
        ok=fread(se,1,sizeof se,meta)==sizeof se;
        if(ok&&cao_image_u32(se)==2u){ /* SHT_SYMTAB */
            ok=!found&&object_frame_u64(se+44)==CAO_PROVIDER_SYMBOL_BYTES;
            found=1;
            off=object_frame_u64(se+12);
            len=object_frame_u64(se+20);
        }
    }
    if(ok)ok=found&&fgetc(meta)==0xa8&&fgetc(meta)==EOF&&!ferror(meta);
    if(fclose(meta))ok=0;
    if(!ok||off<64||off>CAO_IMAGE_SLOT||len<2u*CAO_PROVIDER_SYMBOL_BYTES||
       len%CAO_PROVIDER_SYMBOL_BYTES||len>CAO_IMAGE_SLOT-off)return 0;
    FILE *in=fopen(name,"rb");
    if(!in)return 0;
    struct stat st;
    ok=!fstat(fileno(in),&st)&&S_ISREG(st.st_mode)&&st.st_size>=0&&
       st.st_size<=CAO_IMAGE_SLOT&&off<=(uint64_t)st.st_size&&
       len<=(uint64_t)st.st_size-off&&!fseek(in,(long)off,SEEK_SET);
    FILE *f=ok?fopen(out,"wbx"):NULL;
    if(!f){fclose(in);return 0;}
    const size_t n=(size_t)(len/CAO_PROVIDER_SYMBOL_BYTES);
    for(size_t i=0;ok&&i<n;++i)
        ok=fread(row,1,sizeof row,in)==sizeof row&&fputc(0xa5,f)!=EOF&&fwrite(row,1,sizeof row,f)==sizeof row;
    if(ok)ok=fputc(0xa6,f)!=EOF;
    if(fclose(f))ok=0;
    if(fclose(in))ok=0;
    if(ok)*count=n;
    return ok;
}
/* Send raw relocations in section order. Section association and actual
 * destination/target ranges are still checked again by the loader. */
static int rela_table_frame(const char *name,const char *sections,size_t section_count,
                            const char *out,size_t *count) {
    if(section_count<4||section_count>CAO_PROVIDER_SECTION_LIMIT)return 0;
    unsigned char se[CAO_PROVIDER_SECTION_RECORD],row[CAO_PROVIDER_RELA_BYTES];
    FILE *meta=fopen(sections,"rb"),*in=fopen(name,"rb"),*f=NULL;
    struct stat st;
    size_t n=0;
    int ok=meta&&in&&!fstat(fileno(in),&st)&&S_ISREG(st.st_mode)&&
           st.st_size>=0&&st.st_size<=CAO_IMAGE_SLOT;
    if(ok){f=fopen(out,"wbx");ok=f!=NULL;}
    for(size_t i=0;ok&&i<section_count;++i){
        ok=fread(se,1,sizeof se,meta)==sizeof se;
        if(!ok||cao_image_u32(se)!=4u)continue; /* SHT_RELA */
        const uint64_t off=object_frame_u64(se+12),len=object_frame_u64(se+20);
        if(object_frame_u64(se+44)!=CAO_PROVIDER_RELA_BYTES||
           off>(uint64_t)st.st_size||len>(uint64_t)st.st_size-off||len%CAO_PROVIDER_RELA_BYTES||
           len/CAO_PROVIDER_RELA_BYTES>CAO_PROVIDER_RELA_LIMIT-n||fseek(in,(long)off,SEEK_SET)){
            ok=0;break;
        }
        for(uint64_t done=0;ok&&done<len;done+=CAO_PROVIDER_RELA_BYTES){
            ok=fread(row,1,sizeof row,in)==sizeof row&&fputc(0xa5,f)!=EOF&&
                fwrite(row,1,sizeof row,f)==sizeof row;
            ++n;
        }
    }
    if(ok)ok=fgetc(meta)==0xa8&&fgetc(meta)==EOF&&!ferror(meta)&&fputc(0xa6,f)!=EOF;
    if(f&&fclose(f))ok=0;
    if(in&&fclose(in))ok=0;
    if(meta&&fclose(meta))ok=0;
    if(ok)*count=n;
    return ok;
}
static int native_object_frame(const char *tool,char *mode,const char *object,
                               const char *metadata,const char *out,size_t row,
                               size_t min_count,size_t max_count,size_t *count) {
    char *args[]={(char *)tool,mode,(char *)object,(char *)metadata,NULL};
    if(!step("source-built Cao object frame transport",args,NULL,out))return 0;
    if(!row)return verify_frame(out,65u,0xa5);
    struct stat st;
    if(stat(out,&st)||st.st_size<1||(size_t)st.st_size>1u+row*max_count)return 0;
    const size_t n=((size_t)st.st_size-1u)/row;
    if(n<min_count||n>max_count||!verify_frame(out,n*row+1u,0xa6))return 0;
    *count=n;return 1;
}
// Bridge OS files into the pure Cao SHA-256 u24 padding and compression tools.
static int raw_frame(const char *name,const char *frame) {
    FILE *in=fopen(name,"rb");
    if(!in)return 0;
    struct stat st;
    int ok=fstat(fileno(in),&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&st.st_size<=0xffffff;
    FILE *out=ok?fopen(frame,"wb"):NULL;
    if(!out){fclose(in);return 0;}
    size_t left=(size_t)st.st_size;
    unsigned char len[]={left&255,(left>>8)&255,(left>>16)&255},buf[4096];
    ok=fwrite(len,1,sizeof len,out)==sizeof len;
    while(ok&&left){
        size_t n=left<sizeof buf?left:sizeof buf;
        ok=fread(buf,1,n,in)==n&&fwrite(buf,1,n,out)==n;
        left-=n;
    }
    if(ok)ok=fgetc(in)==EOF&&!ferror(in)&&fputc(0xa5,out)!=EOF;
    if(fclose(in))ok=0;
    if(fclose(out))ok=0;
    return ok;
}
typedef struct {
    char pad[LIMIT],word[LIMIT],compress[LIMIT],bytes[LIMIT];
    char driver[LIMIT],tools[LIMIT];
    int native_image;
} ShaTools;
static int native_digest(const ShaTools *sha,const char *name,const char *lock,
                         const unsigned char *lex_id,size_t id_n,const char *scratch,unsigned char out[32]) {
    char digest[LIMIT],id[LIMIT];
    if(!path(digest,scratch,"sha.native.digest")||!path(id,scratch,"sha.native.identity"))
        return 0;
    int ok=1;
    if(lex_id){
        if(id_n!=96u&&id_n!=128u)return 0;
        FILE *f=fopen(id,"wbx");
        if(!f)return 0;
        ok=fwrite(lex_id,1,id_n,f)==id_n;
        if(fclose(f))ok=0;
    }
    char *plain[]={(char *)sha->driver,(char *)sha->tools,(char *)name,NULL};
    char *verified[]={(char *)sha->driver,(char *)sha->tools,(char *)name,(char *)lock,
                      lex_id?id:"-",NULL};
    ok=ok&&step(lock?"source-built Cao digest and lock verifier":"source-built Cao digest driver",
                lock?verified:plain,NULL,digest);
    FILE *f=ok?fopen(digest,"rb"):NULL;
    ok=f&&fread(out,1,32,f)==32&&fgetc(f)==0xa6&&fgetc(f)==EOF&&!ferror(f);
    if(f&&fclose(f))ok=0;
    if(lex_id)unlink(id);
    unlink(digest);
    return ok;
}
static int file_digest(const ShaTools *sha,const char *name,const char *scratch,
                       unsigned char out[32]) {
    if(sha->native_image)return native_digest(sha,name,NULL,NULL,0,scratch,out);
    char raw[LIMIT],blocks[LIMIT],words[LIMIT],bits[LIMIT],digest[LIMIT];
    if(!path(raw,scratch,"sha.raw")||!path(blocks,scratch,"sha.blocks")||
       !path(words,scratch,"sha.words")||!path(bits,scratch,"sha.bits")||
       !path(digest,scratch,"sha.digest"))return 0;
    char *pad_args[]={(char *)sha->pad,NULL},*word_args[]={(char *)sha->word,NULL};
    char *compress_args[]={(char *)sha->compress,NULL},*bytes_args[]={(char *)sha->bytes,NULL};
    int ok=raw_frame(name,raw)&&step("Cao SHA-256 padding",pad_args,raw,blocks)&&
        step("Cao SHA-256 block decoding",word_args,blocks,words)&&
        step("Cao SHA-256 compression",compress_args,words,bits)&&verify_frame(bits,257,0xa6)&&
        step("Cao SHA-256 digest encoding",bytes_args,bits,digest);
    if(ok){
        FILE *f=fopen(digest,"rb");
        ok=f&&fread(out,1,32,f)==32&&fgetc(f)==0xa6&&fgetc(f)==EOF&&!ferror(f);
        if(f&&fclose(f))ok=0;
    }
    unlink(digest);unlink(bits);unlink(words);unlink(blocks);unlink(raw);
    return ok;
}
static int identity(const char *manifest,unsigned char fields[96]) {
    static const char prefix[]="CAO-NATIVE-ABI\t1\t";
    unsigned char head[sizeof prefix-1];
    FILE *f=fopen(manifest,"rb");
    if(!f)return 0;
    int ok=fread(head,1,sizeof head,f)==sizeof head&&!memcmp(head,prefix,sizeof head);
    for(size_t field=0;ok&&field<2;field++){
        size_t pos=0,limit=field?32:64;
        int ch;
        while((ch=fgetc(f))!=EOF&&ch!='\t'){
            if(pos==limit||ch<0x21||ch>0x7e){ok=0;break;}
            fields[(field?64:0)+pos++]=(unsigned char)ch;
        }
        if(ch!='\t'||!pos)ok=0;
    }
    if(fclose(f))ok=0;
    return ok;
}
static int locked_object(const char *tool,const char *manifest,const char *object,
                         const char *lock,const char *frame,const char *receipt,
                         const ShaTools *sha,const char *scratch) {
    unsigned char fields[160]={0},line[256];
    if(!identity(manifest,fields)||!file_digest(sha,manifest,scratch,fields+96))return 0;
    if(!file_digest(sha,object,scratch,fields+128))return 0;
    FILE *f=fopen(lock,"rb");
    if(!f)return 0;
    size_t n=fread(line,1,sizeof line,f);
    int ok=n>0&&n<sizeof line&&!ferror(f)&&feof(f);
    if(fclose(f)||!ok)return 0;
    f=fopen(frame,"wb");
    if(!f)return 0;
    ok=fputc((int)n,f)!=EOF&&fwrite(fields,1,sizeof fields,f)==sizeof fields&&
        fputc(0xa6,f)!=EOF&&fwrite(line,1,n,f)==n&&fputc(0xa7,f)!=EOF;
    if(fclose(f)||!ok)return 0;
    char *args[]={(char *)tool,NULL};
    return step("Cao static object lock verifier",args,frame,receipt)&&verify_frame(receipt,1,0xa8);
}
static int symbols(const char *sdk,const char *frame,const char *count,const char *output) {
    size_t refs=0;
    if(!*count)return 2;
    for(const unsigned char *p=(const unsigned char *)count;*p;++p){
        if(*p<'0'||*p>'9')return 2;
        refs=refs*10u+(*p-'0');
        if(refs>255)return 2;
    }
    char resolver[LIMIT],staged[LIMIT];
    char *root=realpath(sdk,NULL);
    int n=snprintf(staged,LIMIT,"%s.cao-XXXXXX",output);
    int valid=root&&n>0&&n<LIMIT&&path(resolver,root,"native-toolchain/linux-x64/symbol-resolve");
    free(root);
    if(!valid)return 1;
    if(!mkdtemp(staged))return 1;
    char result[LIMIT];
    if(!path(result,staged,"resolve.frame")){rmdir(staged);return 1;}
    char *args[]={resolver,NULL};
    int ok=step("cross-object symbol resolution",args,frame,result)&&
        verify_frame(result,17u*refs+1u,168);
    if(ok&&link(result,output))ok=0;
    if(!ok)fputs("cao-native-build: symbol result incomplete or output unavailable\n",stderr);
    unlink(result);rmdir(staged);
    return ok?0:1;
}
// Count only full records from the extractor; the Cao resolver validates semantics.
static int reference_count(const char *name,size_t *refs) {
    unsigned char buf[44];
    FILE *f=fopen(name,"rb");
    if(!f)return 0;
    int n=fgetc(f),ok=n>0&&fgetc(f)==0xa6;
    *refs=0;
    for(int j=0;ok&&j<n;j++){
        int type=fgetc(f);
        size_t width=type==1?38:type==2?43:0;
        ok=width&&fread(buf,1,width,f)==width;
        if(type==2)++*refs;
    }
    if(ok)ok=fgetc(f)==0xa7&&fgetc(f)==EOF&&!ferror(f);
    if(fclose(f))ok=0;
    return ok;
}
static int elf_symbols(int argc,char **argv) {
    char extractor[LIMIT],staged[LIMIT];
    char *root=realpath(argv[2],NULL);
    int n=snprintf(staged,LIMIT,"%s.cao-XXXXXX",argv[3]);
    int valid=root&&n>0&&n<LIMIT&&path(extractor,root,"native-toolchain/linux-x64/elf-symbol-normalize");
    free(root);
    if(!valid||!mkdtemp(staged))return 1;
    char frame[LIMIT];
    if(!path(frame,staged,"elf.frame")){rmdir(staged);return 1;}
    char **args=calloc((size_t)argc-2,sizeof *args);
    if(!args){rmdir(staged);return 1;}
    args[0]=extractor;
    for(int k=4;k<argc;k++)args[k-3]=argv[k];
    size_t refs=0;
    int ok=step("ELF symbol extraction",args,NULL,frame)&&reference_count(frame,&refs);
    free(args);
    int rc=1;
    if(ok){
        char count[4];
        snprintf(count,sizeof count,"%u",(unsigned)(refs&255u));
        rc=symbols(argv[2],frame,count,argv[3]);
    }
    unlink(frame);rmdir(staged);return rc;
}
static int elf_link(int argc,char **argv) {
    char linker[LIMIT],resolver[LIMIT],patch[LIMIT],layout[LIMIT],writer[LIMIT],staged[LIMIT];
    char *root=realpath(argv[2],NULL);
    int n=snprintf(staged,LIMIT,"%s.cao-XXXXXX",argv[4]);
    int ok=root&&n>0&&n<LIMIT&&path(linker,root,"native-toolchain/linux-x64/elf-rx-link")&&
        path(resolver,root,"native-toolchain/linux-x64/symbol-resolve")&&
        path(patch,root,"native-toolchain/linux-x64/rel32-patch")&&
        path(layout,root,"native-toolchain/linux-x64/section-layout")&&
        path(writer,root,"native-toolchain/linux-x64/elf-rx-write");
    free(root);
    if(!ok||!mkdtemp(staged))return 1;
    char image[LIMIT];
    if(!path(image,staged,"image.elf")){rmdir(staged);return 1;}
    char **args=calloc((size_t)argc+3,sizeof *args);
    if(!args){rmdir(staged);return 1;}
    args[0]=linker;args[1]=resolver;args[2]=patch;args[3]=layout;args[4]=writer;
    args[5]=argv[3];args[6]=image;
    for(int k=5;k<argc;k++)args[k+2]=argv[k];
    ok=step("ELF link and Cao rel32 application",args,NULL,NULL);
    free(args);
    if(ok&&link(image,argv[4])){
        fprintf(stderr,"cao-native-build: new ELF output required: %s\n",strerror(errno));
        ok=0;
    }
    unlink(image);rmdir(staged);
    return ok?0:1;
}
// Plain source goes straight to the self-hosted core; the old C image driver is
// only used by the explicitly separate bound-provider build below.
static int plain_source(const char *sdk,const char *target,const char *dest,const char *source) {
    unsigned machine=0;
    if(!strcmp(target,"linux-x64"))machine=62;
    else if(!strcmp(target,"linux-arm64"))machine=183;
    else if(!strcmp(target,"linux-riscv64"))machine=243;
    else if(strcmp(target,"win64")){
        fputs("cao-native-build: unsupported target\n",stderr);return 2;
    }
    char core[LIMIT],staged[LIMIT];
    char *root=realpath(sdk,NULL);
    int n=snprintf(staged,LIMIT,"%s.cao-XXXXXX",dest);
    int ok=root&&n>0&&n<LIMIT&&path(core,root,"bootstrap/linux-x64/cao");
    free(root);
    if(!ok||!mkdtemp(staged))return 1;
    char image[LIMIT];
    if(!path(image,staged,"program")){rmdir(staged);return 1;}
    char *args[]={core,(char *)target,(char *)source,image,NULL};
    ok=step("self-hosted Cao compiler",args,NULL,NULL);
    if(ok){
        FILE *f=fopen(image,"rb");
        unsigned char h[20];
        ok=f&&fread(h,1,sizeof h,f)==sizeof h;
        if(ok)ok=machine?!memcmp(h,"\177ELF\2\1\1",7)&&
            h[16]==2&&h[17]==0&&h[18]==machine&&h[19]==0:h[0]=='M'&&h[1]=='Z';
        if(f&&fclose(f))ok=0;
        if(ok&&link(image,dest))ok=0;
        if(!ok)fputs("cao-native-build: invalid executable or new output required\n",stderr);
    }
    unlink(image);rmdir(staged);return ok?0:1;
}
static int abi_shape(const char *tool,const char *path_abi,const char *scratch) {
    char frame[LIMIT],receipt[LIMIT];
    if(!path(frame,scratch,"abi.frame")||!path(receipt,scratch,"abi.receipt"))return 0;
    unsigned char data[65536];
    FILE *f=fopen(path_abi,"rb");
    if(!f)return 0;
    size_t n=fread(data,1,sizeof data,f),lines=0;
    int ok=n>=2&&n<sizeof data&&!ferror(f)&&feof(f)&&data[n-1]=='\n';
    if(fclose(f))ok=0;
    if(!ok)return 0;
    for(size_t i=0;i<n;i++)if(data[i]=='\n')lines++;
    if(lines<=1||lines>256)return 0;
    f=fopen(frame,"wb");
    if(!f)return 0;
    const unsigned char h[]={(unsigned char)n,(unsigned char)(n>>8),0xa6};
    ok=fwrite(h,1,sizeof h,f)==sizeof h&&fwrite(data,1,n,f)==n&&fputc(0xa7,f)!=EOF;
    if(fclose(f))ok=0;
    char *args[]={(char *)tool,NULL};
    ok=ok&&step("Cao ABI grammar validation",args,frame,receipt)&&
        verify_frame(receipt,3u*(lines-1u)+1u,0xa8);
    unlink(receipt);unlink(frame);
    return ok;
}
/* Both C passes must see the same source/bindings, even if the original is edited. */
static int snapshot(const char *src,const char *dst,size_t max,int decoder_frame) {
    FILE *in=fopen(src,"rb");
    if(!in)return 0;
    struct stat st;
    int ok=!fstat(fileno(in),&st)&&S_ISREG(st.st_mode)&&st.st_size>=0&&(size_t)st.st_size<=max;
    FILE *out=ok?fopen(dst,"wb"):NULL;
    if(!out){fclose(in);return 0;}
    unsigned char buf[4096];
    size_t left=(size_t)st.st_size;
    while(ok&&left){
        size_t n=left<sizeof buf?left:sizeof buf;
        ok=fread(buf,1,n,in)==n&&(!decoder_frame||!memchr(buf,0xff,n))&&fwrite(buf,1,n,out)==n;
        left-=n;
    }
    if(ok)ok=fgetc(in)==EOF&&!ferror(in);
    if(ok&&decoder_frame)ok=fputc(0xff,out)!=EOF;
    if(fclose(in))ok=0;
    if(fclose(out))ok=0;
    return ok;
}
static int snapshot_bound(int native,const char *tool,const char *src,const char *dst,
                          char *mode,size_t max,int decoder_frame) {
    if(!native)return snapshot(src,dst,max,decoder_frame);
    char *args[]={(char *)tool,mode,(char *)src,NULL};
    return step("source-built Cao input snapshot",args,NULL,dst);
}
/* Anchor the x86-64 image to the Cao tool's pinned slot map, digest and
 * original full-image lock. Hash only the two immutable exterior slices;
 * Cao checks every interior byte against the canonical empty slot. */
enum { SEED_IMAGE_BYTES=1130008, SEED_SLOT_AT=16672, SEED_LOCK_BYTES=92 };
static int copy_exact(FILE *in,FILE *out,size_t n) {
    unsigned char bytes[4096];
    while(n){
        size_t take=n<sizeof bytes?n:sizeof bytes;
        if(fread(bytes,1,take,in)!=take||fwrite(bytes,1,take,out)!=take)return 0;
        n-=take;
    }
    return 1;
}
static int seed_identity(const char *check,const ShaTools *sha,const char *seed,
                         const char *lock,const char *scratch) {
    char compact[LIMIT],frame[LIMIT],receipt[LIMIT];
    if(!path(compact,scratch,"seed.compact")||!path(frame,scratch,"seed.identity.frame")||
       !path(receipt,scratch,"seed.identity.receipt"))return 0;
    FILE *f=fopen(seed,"rb"),*m=f?fopen(compact,"wb"):NULL;
    struct stat st;
    int ok=f&&m&&!fstat(fileno(f),&st)&&st.st_size==SEED_IMAGE_BYTES&&
        copy_exact(f,m,SEED_SLOT_AT)&&!fseek(f,CAO_IMAGE_SLOT,SEEK_CUR)&&
        copy_exact(f,m,SEED_IMAGE_BYTES-SEED_SLOT_AT-CAO_IMAGE_SLOT)&&
        fgetc(f)==EOF&&!ferror(f);
    if(m&&fclose(m))ok=0;
    unsigned char hash[32];
    ok=ok&&file_digest(sha,compact,scratch,hash);
    FILE *l=ok?fopen(lock,"rb"):NULL,*a=l?fopen(frame,"wb"):NULL;
    ok=ok&&a&&copy_exact(l,a,SEED_LOCK_BYTES)&&fgetc(l)==EOF&&!ferror(l)&&
       fwrite(hash,1,sizeof hash,a)==sizeof hash&&!fseek(f,SEED_SLOT_AT,SEEK_SET)&&
       copy_exact(f,a,CAO_IMAGE_SLOT)&&fputc(0xa7,a)!=EOF;
    if(l&&fclose(l))ok=0;
    if(a&&fclose(a))ok=0;
    if(f&&fclose(f))ok=0;
    char *args[]={(char *)check,NULL};
    ok=ok&&step("Cao runtime seed identity",args,frame,receipt)&&verify_frame(receipt,1,0xa8);
    unlink(compact);unlink(frame);unlink(receipt);
    if(!ok)fputs("cao-native-build: expected the pinned Linux x86-64 runtime seed and lock\n",stderr);
    return ok;
}
/* Preserve the expanded-primitive budget before runs are compacted. */
static int primitive_shape(const char *name) {
    struct stat st;
    if(!stat(name,&st)&&S_ISREG(st.st_mode)&&st.st_size>0&&
       st.st_size<=4u*1024u*1024u+1u&&verify_frame(name,(size_t)st.st_size,0xa8))return 1;
    fputs("cao-native-build: incomplete or oversized Cao primitive stream\n",stderr);
    return 0;
}
/* Attach the count from the verified binding manifest to the fused events. */
static int count_frame(const char *count,const char *fused,const char *out) {
    if(!verify_frame(count,3u,0xa3))return 0;
    FILE *n=fopen(count,"rb"),*in=fopen(fused,"rb"),*f=fopen(out,"wb");
    unsigned char h[3],buf[4096];
    struct stat st;
    int ok=n&&in&&f&&!fstat(fileno(in),&st)&&st.st_size>0&&st.st_size<=8u*1024u*1024u+1u&&
           verify_frame(fused,(size_t)st.st_size,0xa9)&&
           fread(h,1,sizeof h,n)==sizeof h&&cao_image_u16(h)<=512u&&
           fwrite(h,1,sizeof h,f)==sizeof h;
    while(ok){
        size_t got=fread(buf,1,sizeof buf,in);
        if(got&&fwrite(buf,1,got,f)!=got){ok=0;break;}
        if(got<sizeof buf){ok=feof(in)&&!ferror(in);break;}
    }
    if(n&&fclose(n))ok=0;
    if(in&&fclose(in))ok=0;
    if(f&&fclose(f))ok=0;
    return ok;
}
static uint32_t u24(const unsigned char *p){
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16;
}
/* Apply ordinal-indexed fixups produced by Cao. No offset or span arithmetic. */
static int install_loop_spans(const char *skeletal,const char *spans,const char *plan) {
    FILE *in=fopen(skeletal,"rb"),*map=fopen(spans,"rb");
    struct stat st,mst;
    int ok=in&&map&&!fstat(fileno(in),&st)&&!fstat(fileno(map),&mst)&&
         st.st_size>=2&&(st.st_size-2)%5==0&&st.st_size<=CAO_IMAGE_SLOT&&
         mst.st_size>=1&&(mst.st_size-1)%9==0&&
         mst.st_size<=9*((st.st_size-2)/5/2)+1&&
         verify_frame(skeletal,(size_t)st.st_size,0xa7)&&
         verify_frame(spans,(size_t)mst.st_size,0xa2);
    size_t size=ok?(size_t)st.st_size:0, rows=ok?(size-2u)/5u:0;
    unsigned char *buf=ok?malloc(size):NULL;
    unsigned char *used=ok?calloc(rows?rows:1u,1):NULL;
    ok=ok&&buf&&used&&fread(buf,1,size,in)==size&&buf[0]==0xa4;
    for(size_t i=0;ok&&i<(size_t)(mst.st_size-1)/9u;++i){
        unsigned char rec[9];
        if(fread(rec,1,sizeof rec,map)!=sizeof rec){ok=0;break;}
        size_t op=u24(rec),cl=u24(rec+3);
        if(op>=cl||cl>=rows||used[op]||used[cl]||buf[1+5u*op]!=9||buf[1+5u*cl]!=10||
           cao_image_u32(buf+2+5u*op)||cao_image_u32(buf+2+5u*cl)){ok=0;break;}
        cao_image_p32(buf+2+5u*op,u24(rec+6));
        cao_image_p32(buf+2+5u*cl,u24(rec+6));
        used[op]=used[cl]=1;
    }
    for(size_t i=0;ok&&i<rows;++i)
        if((buf[1+5u*i]==9||buf[1+5u*i]==10)&&!used[i])ok=0;
    FILE *f=ok?fopen(plan,"wb"):NULL;
    ok=ok&&f&&fwrite(buf,1,size,f)==size;
    if(f&&fclose(f))ok=0;
    if(in&&fclose(in))ok=0;
    if(map&&fclose(map))ok=0;
    free(used);free(buf);
    if(!ok)fputs("cao-native-build: invalid Cao loop layout\n",stderr);
    return ok;
}
/* Independently verify the emitted code size against the lowered plan. */
static int machine_shape(const char *plan,const char *machine) {
    FILE *f=fopen(plan,"rb");
    if(!f)return 0;
    size_t n=13u, begin[120];
    uint32_t span[120];
    unsigned depth=0;
    int ok=fgetc(f)==0xa4;
    while(ok){
        int op=fgetc(f);
        if(op==0xa7){ok=!depth&&fgetc(f)==EOF&&!ferror(f);break;}
        size_t width=op==9?21u:op==10?5u:(op>=1&&op<=7&&op!=3)?25u:0u;
        unsigned char imm[4];
        if(!width||width>CAO_IMAGE_SLOT-CAO_IMAGE_HEADER-n||
           fread(imm,1,sizeof imm,f)!=sizeof imm){ok=0;break;}
        if(op==9){
            if(depth>=120u){ok=0;break;}
            begin[depth]=n+width;
            span[depth++]=cao_image_u32(imm);
        }else if(op==10){
            if(!depth){ok=0;break;}
            --depth;
            if(cao_image_u32(imm)!=span[depth]||n-begin[depth]!=span[depth]){
                ok=0;break;
            }
        }
        n+=width;
    }
    if(fclose(f))ok=0;
    if(!(ok&&verify_frame(machine,n+1u,0xa8))){
        fputs("cao-native-build: invalid Cao x86-64 application code\n",stderr);return 0;
    }
    return 1;
}
/* Install the Cao output only at the reserved ABI table boundaries. */
static int install_abi_tables(const char *image_frame,const char *table) {
    FILE *f=fopen(image_frame,"r+b");
    if(!f)return 0;
    unsigned char h[10],slot[16],row[CAO_IMAGE_BIND];
    size_t prefix=0,replace=0,suffix=0,start=0,metadata=0;
    int ok=fread(h,1,sizeof h,f)==sizeof h&&h[9]==0xa6;
    if(ok){
        size_t v[3];
        for(unsigned i=0;i<3;i++)v[i]=(size_t)h[i*3]|(size_t)h[i*3+1]<<8|(size_t)h[i*3+2]<<16;
        prefix=v[0];replace=v[1];suffix=v[2];start=sizeof h+prefix+replace;
        ok=replace>=sizeof slot&&replace<=CAO_IMAGE_SLOT-16u&&
           verify_frame(image_frame,start+replace+suffix+1u,0xa7)&&
           !fseek(f,(long)start,SEEK_SET)&&fread(slot,1,sizeof slot,f)==sizeof slot;
    }
    if(ok){
        size_t size=cao_image_u32(slot),used=cao_image_u32(slot+4),packages=cao_image_u32(slot+12);
        const size_t rows=cao_image_u32(slot+8);
        ok=rows<=512u&&packages<=32u&&used<=replace&&size==replace+16u;
        if(ok){
            metadata=packages*(CAO_IMAGE_LOOKUP+CAO_IMAGE_PROVIDER)+rows*CAO_IMAGE_BIND;
            ok=metadata<=replace&&size==CAO_IMAGE_HEADER+used+metadata&&
                verify_frame(table,metadata+1u,0xa8);
        }
    }
    FILE *in=ok?fopen(table,"rb"):NULL;
    ok=ok&&in!=NULL;
    if(ok)start+=replace-metadata;
    for(size_t i=0;ok&&i<metadata;){
        const size_t n=metadata-i<sizeof row?metadata-i:sizeof row;
        const long where=(long)(start+i);
        ok=!fseek(f,where,SEEK_SET)&&fread(row,1,n,f)==n;
        for(size_t j=0;ok&&j<n;j++)if(row[j])ok=0;
        if(ok)ok=fread(row,1,n,in)==n&&!fseek(f,where,SEEK_SET)&&fwrite(row,1,n,f)==n;
        i+=n;
    }
    if(in&&fclose(in))ok=0;
    if(fclose(f))ok=0;
    if(!ok)fputs("cao-native-build: invalid Cao ABI tables or reserved image range\n",stderr);
    return ok;
}
static int publish_bound(const char *writer,const char *seed,const char *frame,const char *dest) {
    char staged[LIMIT],image[LIMIT];
    struct stat st;
    int n=snprintf(staged,LIMIT,"%s.cao-XXXXXX",dest);
    if(n<=0||n>=LIMIT||stat(seed,&st)||!S_ISREG(st.st_mode)||st.st_size<=0||
       st.st_size>0xffffff||!mkdtemp(staged))return 0;
    if(!path(image,staged,"program")){rmdir(staged);return 0;}
    char *args[]={(char *)writer,NULL};
    int ok=step("Cao bound image writer",args,frame,image)&&
        verify_frame(image,(size_t)st.st_size+1u,0xa8)&&
        !truncate(image,st.st_size)&&!chmod(image,0755)&&!link(image,dest);
    if(!ok)fputs("cao-native-build: incomplete bound program or new output required\n",stderr);
    unlink(image);rmdir(staged);return ok;
}
static int choices_load(const char *file,uint8_t *bytes,size_t max,size_t *n) {
    FILE *f=fopen(file,"rb");
    if(!f)return 0;
    size_t got=fread(bytes,1,2u*max+1u,f);
    int ok=got>=3&&(got&1u)&&bytes[got-1u]==0xa8&&fgetc(f)==EOF&&!ferror(f);
    if(fclose(f))ok=0;
    if(ok)*n=(got-1u)/2u;
    return ok;
}
/* The source-built driver emits the CAB4 format and a
 * bounded package/version receipt. The transitioning consumer does not
 * rescan textual ABI here. */
static int abi_carrier(const char *pack,const char *tools,const char *raw,const char *out,
                       const char *identity_file) {
    char *args[]={(char *)pack,(char *)tools,(char *)raw,(char *)identity_file,NULL};
    struct stat st;
    int ok=step("source-built Cao ABI envelope",args,NULL,out)&&
        !stat(out,&st)&&st.st_size>=CAO_ABI_WIRE_HEADER+3u+CAO_ABI_SIG_WIDTH+1u&&
        st.st_size<=CAO_ABI_WIRE_HEADER+CAO_ABI_RAW_MAX+CAO_LEX_WIRE_MAX+CAO_ABI_SIG_MAX&&
        verify_frame(out,(size_t)st.st_size,0xa8);
    return ok&&!stat(identity_file,&st)&&st.st_size==96;
}
/* Transport decimal route fields verbatim as canonical numeric keys.
 * The existing pure Cao matcher, not the host, proves one hit per row. */
enum { ABI_ROUTES_MAX=512, ABI_ROUTE_WIDTH=8, ABI_METHOD_NAME_MAX=63 };
typedef struct {
    uint8_t route[ABI_ROUTE_WIDTH], name[ABI_METHOD_NAME_MAX], name_len;
} AbiKey;
static int abi_keys_collect(const char *tool,const char *carrier,const char *scratch,
                            AbiKey keys[ABI_ROUTES_MAX],size_t *count) {
    char receipt[LIMIT];
    if(!path(receipt,scratch,"abi.keys.receipt"))return 0;
    char *args[]={(char *)tool,NULL};
    if(!step("source-built Cao ABI key extraction",args,carrier,receipt)){
        unlink(receipt);return 0;
    }
    FILE *f=fopen(receipt,"rb");
    int ok=f!=NULL,marker=0;
    const size_t first=*count;
    if(f){
        while(ok&&(marker=fgetc(f))!=EOF&&marker!=0xa8){
            uint8_t row[ABI_ROUTE_WIDTH+1+ABI_METHOD_NAME_MAX];
            row[0]=(uint8_t)marker;
            if(*count==ABI_ROUTES_MAX||fread(row+1,1,sizeof row-1,f)!=sizeof row-1){
                ok=0;break;
            }
            const uint8_t len=row[ABI_ROUTE_WIDTH];
            for(unsigned i=0;i<ABI_ROUTE_WIDTH;++i)if(!row[i]||row[i]>16)ok=0;
            if(!ok||!len||len>ABI_METHOD_NAME_MAX){ok=0;break;}
            AbiKey *key=keys+*count;
            key->name_len=len;
            memcpy(key->route,row,ABI_ROUTE_WIDTH);
            memcpy(key->name,row+ABI_ROUTE_WIDTH+1,len);
            ++*count;
        }
        ok=ok&&marker==0xa8&&*count>first&&fgetc(f)==EOF&&!ferror(f);
        if(fclose(f))ok=0;
    }
    unlink(receipt);
    return ok;
}
static int abi_keys_prove(const char *tool,const AbiKey *keys,size_t count,
                          int names,const char *scratch) {
    uint8_t proof[2u*ABI_ROUTES_MAX+1u];
    size_t n=0;
    char frame[LIMIT],out[LIMIT];
    if(!path(frame,scratch,names?"abi.name.query":"abi.route.query")||
       !path(out,scratch,names?"abi.name.proof":"abi.route.proof"))return 0;
    FILE *f=fopen(frame,"wb");
    if(!f)return 0;
    int ok=fputc(0xa6,f)!=EOF;
    for(size_t i=0;i<count&&ok;++i){
        const unsigned len=names?keys[i].name_len:ABI_ROUTE_WIDTH;
        const uint8_t *left=names?keys[i].name:keys[i].route;
        ok=fputc(0xb0,f)!=EOF;
        for(size_t j=0;j<count&&ok;++j){
            if(names&&keys[j].name_len!=len)continue;
            const uint8_t *right=names?keys[j].name:keys[j].route;
            uint8_t row[4u+2u*ABI_METHOD_NAME_MAX]={0xb2,(uint8_t)j,(uint8_t)(j>>8),(uint8_t)len};
            for(unsigned k=0;k<len;++k){
                row[4u+2u*k]=left[k];row[5u+2u*k]=right[k];
            }
            ok=fwrite(row,1,4u+2u*len,f)==4u+2u*len;
        }
        if(ok)ok=fputc(0xb1,f)!=EOF;
    }
    if(ok)ok=fputc(0xa7,f)!=EOF;
    if(fclose(f))ok=0;
    char *args[]={(char *)tool,NULL};
    ok=ok&&step(names?"Cao ABI method-name uniqueness":"Cao ABI route uniqueness",args,frame,out)&&
        choices_load(out,proof,ABI_ROUTES_MAX,&n)&&n==count;
    for(size_t i=0;ok&&i<count;++i)ok=cao_image_u16(proof+2u*i)==i;
    unlink(frame);unlink(out);
    return ok;
}
static int abi_declarations_unique(const char *tool,const char *keys_tool,const char *builtin,const char *provider,const char *scratch) {
    AbiKey keys[ABI_ROUTES_MAX];
    size_t count=0;
    if(!abi_keys_collect(keys_tool,builtin,scratch,keys,&count)||(provider&&!abi_keys_collect(keys_tool,provider,scratch,keys,&count))){
        fputs("cao-native-build: invalid Cao ABI key transport\n",stderr);return 0;
    }
    if(!abi_keys_prove(tool,keys,count,0,scratch)){
        fputs("cao-native-build: Cao ABI duplicate route or invalid route proof\n",stderr);return 0;
    }
    if(!abi_keys_prove(tool,keys,count,1,scratch)){
        fputs("cao-native-build: Cao ABI duplicate method name or invalid name proof\n",stderr);return 0;
    }
    return 1;
}
int main(int argc,char **argv) {
    if(argc==6&&!strcmp(argv[1],"--plain-target"))return plain_source(argv[2],argv[3],argv[4],argv[5]);
    if(argc>=6&&!strcmp(argv[1],"--link-elf"))return elf_link(argc,argv);
    if(argc>=5&&!strcmp(argv[1],"--resolve-elf"))return elf_symbols(argc,argv);
    if(argc==6&&!strcmp(argv[1],"--resolve-symbols"))return symbols(argv[2],argv[3],argv[4],argv[5]);
    if(argc==2&&!strcmp(argv[1],"--help")){
        puts("usage:\n"
             "  cao-native-build SDK OUTPUT SOURCE.cao\n"
             "  cao-native-build --plain-target SDK TARGET OUTPUT SOURCE.cao\n"
             "  cao-native-build SDK OUTPUT SOURCE.cao BINDINGS PROVIDER.tsv PROVIDER.lock PROVIDER.caohex PROVIDER-object.lock\n"
             "  cao-native-build --resolve-symbols SDK FRAME EXPECTED-REFERENCES OUTPUT\n"
             "  cao-native-build --resolve-elf SDK OUTPUT OBJECT.o [OBJECT.o ...]\n"
             "  cao-native-build --provider-object SDK OUTPUT SOURCE BIND ABI ABI_LOCK OBJECT.o OBJ_LOCK\n"
             "  cao-native-build --link-elf SDK ENTRY OUTPUT OBJECT.o [OBJECT.o ...]\n"
             "  cao-native-build --native-bound SDK OUTPUT SOURCE.cao BIND (standard library only)\n"
             "  cao-native-build --native-bound [--provider-object] SDK OUTPUT SOURCE.cao BIND ABI ABI_LOCK INPUT OBJ_LOCK");
        return 0;
    }
    const int native_image=argc>=2&&!strcmp(argv[1],"--native-bound");
    if(native_image){--argc;++argv;}
    const int input_object=argc>=2&&!strcmp(argv[1],"--provider-object");
    if(input_object){--argc;++argv;}
    if(argc==4&&!input_object&&!native_image)return plain_source(argv[1],"linux-x64",argv[2],argv[3]);
    const int builtin_only=native_image&&!input_object&&argc==5;
    if(argc!=9&&!builtin_only){
        fputs("cao-native-build: expected plain source or a bound single-provider build; see --help\n",stderr);
        return 2;
    }
    // The SDK path is explicitly offered by the caller. Trust only that tool root.
    char *root=realpath(argv[1],NULL);
    char image_compiler[LIMIT],image_finalize[LIMIT],native_lower[LIMIT],native_tools[LIMIT],object_frames[LIMIT],abi_envelope[LIMIT],binding_match[LIMIT],binding_types[LIMIT],binding_lex[LIMIT],cao[LIMIT],seed_input[LIMIT],seed_lock_input[LIMIT],seed_check[LIMIT],seed[LIMIT],seed_lock[LIMIT],abi[LIMIT],abi_lock[LIMIT],slot_writer[LIMIT],abi_validator[LIMIT];
    char encode[LIMIT],pack[LIMIT],lock_tool[LIMIT],binding_writer[LIMIT],machine_writer[LIMIT],source_decoder[LIMIT],primitive_fold[LIMIT],structure[LIMIT],layout[LIMIT],elf_header[LIMIT],elf_sections[LIMIT],elf_symbols[LIMIT],elf_rela[LIMIT],provider_patch[LIMIT],provider_layout[LIMIT],provider_compose[LIMIT],provider_entry[LIMIT],provider_reloc_plan[LIMIT],provider_owner[LIMIT],abi_records_tool[LIMIT],bound_schedule[LIMIT],front_data[LIMIT],query_plan_tool[LIMIT],record_reader[LIMIT],abi_keys_tool[LIMIT],binding_shape_tool[LIMIT],query_source_tool[LIMIT];
    ShaTools sha;
    sha.native_image=native_image;
    int valid=root&&
        path(image_compiler,root,"native-toolchain/experimental/linux-x64/cao-image-seed")&&
        path(image_finalize,root,"native-toolchain/experimental/linux-x64/cao-finalize-image")&&
        path(native_lower,root,"native-toolchain/experimental/linux-x64/cao-lower-x64")&&
        path(native_tools,root,"native-toolchain/linux-x64")&&
        path(object_frames,root,"native-toolchain/experimental/linux-x64/cao-object-frames")&&
        path(abi_envelope,root,"native-toolchain/experimental/linux-x64/cao-abi-envelope")&&
        path(sha.driver,root,"native-toolchain/experimental/linux-x64/cao-sha256")&&
        path(sha.tools,root,"native-toolchain/linux-x64")&&
        path(binding_match,root,"native-toolchain/linux-x64/native-binding-match")&&
        path(binding_types,root,"native-toolchain/linux-x64/native-binding-types")&&
        path(binding_lex,root,"native-toolchain/linux-x64/native-binding-lex")&&
        path(cao,root,"native-toolchain/linux-x64/cao-bound-frame")&&
        path(provider_patch,root,"native-toolchain/linux-x64/rel32-patch")&&
        path(abi_records_tool,root,"native-toolchain/experimental/linux-x64/cao-abi-records")&&
        path(query_source_tool,root,"native-toolchain/experimental/linux-x64/cao-query-source")&&
        path(binding_shape_tool,root,"native-toolchain/experimental/linux-x64/cao-binding-shape")&&
        path(abi_keys_tool,root,"native-toolchain/experimental/linux-x64/cao-abi-keys")&&
        path(record_reader,root,"native-toolchain/experimental/linux-x64/cao-record-reader")&&
        path(query_plan_tool,root,"native-toolchain/experimental/linux-x64/cao-query-plan")&&
        path(front_data,root,"native-toolchain/experimental/linux-x64/cao-front-data")&&
        path(bound_schedule,root,"native-toolchain/experimental/linux-x64/cao-bound-schedule")&&
        path(provider_owner,root,"native-toolchain/experimental/linux-x64/cao-provider-owner")&&
        path(provider_reloc_plan,root,"native-toolchain/experimental/linux-x64/cao-provider-reloc-plan")&&
        path(provider_entry,root,"native-toolchain/experimental/linux-x64/cao-provider-entry")&&
        path(provider_compose,root,"native-toolchain/experimental/linux-x64/cao-provider-compose")&&
        path(provider_layout,root,"native-toolchain/linux-x64/section-layout")&&
        path(elf_rela,root,"native-toolchain/linux-x64/native-provider-elf-rela")&&
        path(elf_symbols,root,"native-toolchain/linux-x64/native-provider-elf-symbols")&&
        path(elf_sections,root,"native-toolchain/linux-x64/native-provider-elf-sections")&&
        path(elf_header,root,"native-toolchain/linux-x64/native-provider-elf-header")&&
        path(structure,root,"native-toolchain/linux-x64/native-structure")&&
        path(layout,root,"native-toolchain/linux-x64/native-loop-layout")&&
        path(primitive_fold,root,"native-toolchain/linux-x64/native-primitive-fold")&&
        path(source_decoder,root,"native-toolchain/linux-x64/native-source-decode")&&
        path(machine_writer,root,"native-toolchain/linux-x64/native-x64-app-code")&&
        path(binding_writer,root,"native-toolchain/linux-x64/native-binding-table")&&
        path(slot_writer,root,"native-toolchain/linux-x64/native-slot-write")&&
        path(abi_validator,root,"native-toolchain/linux-x64/abi-validate")&&path(seed_input,root,"stdlib/native/image/linux-x64/cao-seed")&&
        path(seed_lock_input,root,"stdlib/native/image/linux-x64/cao-seed.lock")&&
        path(seed_check,root,"native-toolchain/linux-x64/native-seed-identity")&&
        path(abi,root,"stdlib/native/abi.tsv")&&path(abi_lock,root,"stdlib/native/abi.lock")&&
        path(encode,root,"native-toolchain/linux-x64/provider-hex")&&
        path(pack,root,"native-toolchain/linux-x64/elf-object-pack")&&
        path(lock_tool,root,"native-toolchain/linux-x64/static-object-lock-verify")&&
        path(sha.pad,root,"native-toolchain/linux-x64/sha256-framepad-u24")&&
        path(sha.word,root,"native-toolchain/linux-x64/sha256-wordframe")&&
        path(sha.compress,root,"native-toolchain/linux-x64/sha256-block-driver-matrix")&&
        path(sha.bytes,root,"native-toolchain/linux-x64/sha256-digestbytes");
    free(root);
    if(!valid){fputs("cao-native-build: invalid SDK root\n",stderr);return 1;}

    char scratch[]="/tmp/cao-native-build.XXXXXX";
    if(!mkdtemp(scratch)){perror("cao-native-build: staging directory");return 1;}
    char frame[LIMIT],obj[LIMIT],lock_frame[LIMIT],receipt[LIMIT],image_frame[LIMIT],header_frame[LIMIT],header_receipt[LIMIT],section_frame[LIMIT],section_receipt[LIMIT],symbol_frame[LIMIT],symbol_receipt[LIMIT],rela_frame[LIMIT],rela_receipt[LIMIT];
    char bind_frame[LIMIT],bind_raw_words[LIMIT],bind_words[LIMIT],bind_checked[LIMIT],iq[LIMIT],imports[LIMIT],unsigned_decisions[LIMIT],decisions[LIMIT];
    char lock_schedule[LIMIT],binding_schedule[LIMIT],builtin_id_path[LIMIT],provider_id_path[LIMIT];
    char object_schedule[LIMIT],object_identity_path[LIMIT],object_digest_path[LIMIT];
    char source_digest_path[LIMIT],builtin_digest_path[LIMIT],provider_digest_path[LIMIT],provider_text[LIMIT];
    char schedule_frame[LIMIT],query_frame[LIMIT],matched[LIMIT],type_frame[LIMIT],typed[LIMIT],records[LIMIT],table[LIMIT],plan[LIMIT],code[LIMIT],source[LIMIT],bindings[LIMIT],source_frame[LIMIT],events[LIMIT],fused[LIMIT],count[LIMIT],struct_frame[LIMIT],skeletal[LIMIT],spans[LIMIT];
    if(!path(frame,scratch,"provider.frame")||!path(obj,scratch,"provider.o")||
       !path(seed,scratch,"runtime.seed")||!path(seed_lock,scratch,"runtime.seed.lock")||
       !path(lock_frame,scratch,"lock.frame")||!path(receipt,scratch,"lock.receipt")||
       !path(rela_frame,scratch,"object-rela.frame")||!path(rela_receipt,scratch,"object-rela.receipt")||
       !path(symbol_frame,scratch,"object-symbols.frame")||!path(symbol_receipt,scratch,"object-symbols.receipt")||
       !path(section_frame,scratch,"object-sections.frame")||!path(section_receipt,scratch,"object-sections.receipt")||
       !path(header_frame,scratch,"object-header.frame")||!path(header_receipt,scratch,"object-header.receipt")||
       !path(image_frame,scratch,"image.frame")||
       !path(bind_frame,scratch,"binding.source.frame")||!path(bind_raw_words,scratch,"binding.raw.words")||!path(bind_words,scratch,"binding.words")||!path(bind_checked,scratch,"binding.checked")||
       !path(iq,scratch,"import.query")||!path(imports,scratch,"import.match")||
       !path(unsigned_decisions,scratch,"import.decisions")||
       !path(object_schedule,scratch,"object.schedule")||!path(object_identity_path,scratch,"object.identity")||
       !path(object_digest_path,scratch,"object.digest")||!path(lock_schedule,scratch,"lock.schedule")||!path(binding_schedule,scratch,"binding.schedule")||
       !path(builtin_id_path,scratch,"builtin.identity")||!path(provider_id_path,scratch,"provider.identity")||
       !path(source_digest_path,scratch,"source.digest")||!path(builtin_digest_path,scratch,"builtin.digest")||
       !path(provider_digest_path,scratch,"provider.digest")||!path(provider_text,scratch,"provider.text")||
       !path(decisions,scratch,"namespace.receipt")||
       !path(query_frame,scratch,"binding.query")||!path(matched,scratch,"binding.match")||
       !path(schedule_frame,scratch,"bound.schedule")||!path(type_frame,scratch,"binding.types")||!path(typed,scratch,"binding.typed")||!path(records,scratch,"bindings.frame")||
       !path(table,scratch,"bindings.table")||!path(plan,scratch,"machine.plan")||
       !path(code,scratch,"machine.code")||!path(source,scratch,"source.cao")||
       !path(bindings,scratch,"source.bind")||!path(source_frame,scratch,"source.frame")||
       !path(events,scratch,"source.events")||!path(fused,scratch,"source.fused")||
       !path(count,scratch,"callsite.count")||!path(struct_frame,scratch,"structure.frame")||
       !path(skeletal,scratch,"structure.plan")||!path(spans,scratch,"loop.spans")){
        rmdir(scratch);return 1;
    }
    char *enc_args[]={encode,NULL},*pack_args[]={pack,NULL};
    int ok=native_image||(snapshot(seed_input,seed,SEED_IMAGE_BYTES,0)&&
        snapshot(seed_lock_input,seed_lock,SEED_LOCK_BYTES,0));
    if(!ok)fputs("cao-native-build: could not stage runtime seed and lock\n",stderr);
    if(ok&&!native_image)ok=seed_identity(seed_check,&sha,seed,seed_lock,scratch);
    char pinned_abi[LIMIT],pinned_abi_lock[LIMIT],pinned_provider[LIMIT],pinned_provider_lock[LIMIT],pinned_object_lock[LIMIT];
    char builtin_wire[LIMIT]={0},provider_wire[LIMIT]={0};
    const char *builtin_abi=abi,*builtin_lock=abi_lock;
    const char *provider_abi=builtin_only?NULL:argv[5],*provider_lock=builtin_only?NULL:argv[6];
    const char *object_lock=builtin_only?NULL:argv[8];
    pinned_abi[0]=pinned_abi_lock[0]=pinned_provider[0]=pinned_provider_lock[0]=pinned_object_lock[0]=0;
    if(ok&&native_image){
        ok=path(pinned_abi,scratch,"builtin.abi")&&path(pinned_abi_lock,scratch,"builtin.lock")&&
           snapshot_bound(native_image,front_data,builtin_abi,pinned_abi,"a",262144u,0)&&snapshot_bound(native_image,front_data,builtin_lock,pinned_abi_lock,"a",262144u,0);
        if(ok){builtin_abi=pinned_abi;builtin_lock=pinned_abi_lock;}
        if(ok&&!builtin_only){
            ok=path(pinned_provider,scratch,"provider.abi")&&path(pinned_provider_lock,scratch,"provider.lock")&&
               path(pinned_object_lock,scratch,"provider.objlock")&&
               snapshot_bound(native_image,front_data,provider_abi,pinned_provider,"a",262144u,0)&&snapshot_bound(native_image,front_data,provider_lock,pinned_provider_lock,"a",262144u,0)&&
               snapshot_bound(native_image,front_data,object_lock,pinned_object_lock,"a",262144u,0);
            if(ok){provider_abi=pinned_provider;provider_lock=pinned_provider_lock;object_lock=pinned_object_lock;}
        }
        if(!ok)fputs("cao-native-build: could not snapshot ABI files and locks\n",stderr);
    }
    if(ok&&!native_image){
        ok=abi_shape(abi_validator,builtin_abi,scratch)&&(builtin_only||abi_shape(abi_validator,provider_abi,scratch));
        if(!ok)fputs("cao-native-build: Cao ABI grammar rejected\n",stderr);
    }
    if(ok){
        ok=snapshot_bound(native_image,front_data,argv[3],source,"s",4u*1024u*1024u,0)&&snapshot_bound(native_image,front_data,argv[4],bindings,"a",262144u,0)&&
           (native_image||snapshot(source,source_frame,4u*1024u*1024u,1));
        if(!ok)fputs("cao-native-build: could not stage source and bindings\n",stderr);
    }
    if(ok&&native_image){
        ok=path(builtin_wire,scratch,"builtin.abi.wire")&&
            abi_carrier(abi_envelope,native_tools,builtin_abi,builtin_wire,builtin_id_path)&&
            (builtin_only||(path(provider_wire,scratch,"provider.abi.wire")&&
            abi_carrier(abi_envelope,native_tools,provider_abi,provider_wire,provider_id_path)));
        if(!ok)fputs("cao-native-build: invalid Cao ABI lexer carrier\n",stderr);
    }
    const char *builtin_input=native_image?builtin_wire:builtin_abi;
    const char *provider_input=builtin_only?NULL:(native_image?provider_wire:provider_abi);
    if(ok&&native_image){
        const char *roles[]={sha.driver,sha.tools,source,bindings,builtin_abi,builtin_lock,
            builtin_id_path,source_digest_path,builtin_digest_path,provider_abi,provider_lock,
            provider_id_path,provider_digest_path};
        char *args[]={bound_schedule,NULL};
        ok=write_role_frame(lock_schedule,"CBL1",roles,builtin_only?9:13,!builtin_only)&&
           step("Cao source and ABI lock preflight",args,lock_schedule,NULL)&&
           verify_frame(source_digest_path,33,0xa6)&&verify_frame(builtin_digest_path,33,0xa6)&&
           (builtin_only||verify_frame(provider_digest_path,33,0xa6));
        if(!ok)fputs("cao-native-build: Cao source binding or ABI lock rejected\n",stderr);
    }
    if(ok&&native_image)
        ok=abi_declarations_unique(binding_match,abi_keys_tool,builtin_input,provider_input,scratch);
    if(ok&&native_image){
        struct stat st;
        char *lex[]={binding_lex,NULL},*reader[]={record_reader,NULL},*shape[]={binding_shape_tool,NULL};
        ok=snapshot_bound(native_image,front_data,bindings,bind_frame,"f",262144u,1)&&
           step("Cao raw binding lexer",lex,bind_frame,bind_raw_words)&&
           step("Cao binding record reader",reader,bind_raw_words,bind_words)&&
           !stat(bind_words,&st)&&st.st_size>=2&&st.st_size<=3u*262144u+3u&&
           verify_frame(bind_words,(size_t)st.st_size,0xa8)&&
           step("source-built Cao binding shape validation",shape,bind_words,bind_checked)&&
           verify_frame(bind_checked,(size_t)st.st_size,0xa8);
        if(!ok)fputs("cao-native-build: invalid raw binding syntax or receipt\n",stderr);
    }
    const char *bind_input=native_image?bind_checked:bindings;
    if(ok&&native_image){
        const char *roles[]={cao,image_frame,source,bind_input,builtin_input,builtin_lock,
            binding_match,binding_types,front_data,iq,imports,unsigned_decisions,query_frame,
            matched,decisions,type_frame,typed,query_plan_tool,query_source_tool,count,provider_input,provider_lock};
        char *args[]={bound_schedule,NULL};
        struct stat st;
        ok=write_role_frame(binding_schedule,"CBQ3",roles,builtin_only?20:22,!builtin_only)&&
           step("Cao library binding preflight",args,binding_schedule,NULL)&&
           !stat(typed,&st)&&st.st_size>=9&&st.st_size<=86017&&
           verify_frame(typed,(size_t)st.st_size,0xa8)&&verify_frame(count,3,0xa3);
        if(!ok)fputs("cao-native-build: Cao rejected imports, methods or binding types\n",stderr);
    }
    if(ok&&!input_object&&!builtin_only){
        ok=(!native_image||snapshot_bound(1,front_data,argv[7],provider_text,"a",262144u,0))&&
           step("provider byte/branch encoding",enc_args,native_image?provider_text:argv[7],frame)&&verify_frame(frame,321,165);
        if(!ok)fputs("cao-native-build: provider encoder did not complete the frame\n",stderr);
    }
    if(ok&&!builtin_only){
        char *decode_header[]={elf_header,NULL};
        ok=(input_object?snapshot_bound(native_image,front_data,argv[7],obj,"o",CAO_IMAGE_SLOT,0):
                         step("native ELF packaging",pack_args,frame,obj))&&
           (native_image?native_object_frame(object_frames,"h",obj,NULL,header_frame,0,0,0,NULL):
                         object_header_frame(obj,header_frame))&&
           step("Cao provider ELF header decoding",decode_header,header_frame,header_receipt)&&
           verify_frame(header_receipt,7,0xa8);
        if(!ok)fputs("cao-native-build: provider object has no valid ELF frame\n",stderr);
    }
    if(ok&&!builtin_only){
        if(native_image){
            const char *roles[]={front_data,sha.driver,sha.tools,obj,object_lock,provider_id_path,
                provider_digest_path,object_identity_path,object_digest_path};
            char *args[]={bound_schedule,NULL};
            ok=write_role_frame(object_schedule,"CBO1",roles,9,0)&&
               step("Cao static object lock preflight",args,object_schedule,NULL)&&
               verify_frame(object_digest_path,33,0xa6);
        }else ok=locked_object(lock_tool,provider_abi,obj,object_lock,lock_frame,receipt,&sha,scratch);
        if(!ok)fputs("cao-native-build: Cao object lock rejected\n",stderr);
    }
    if(ok&&!builtin_only){
        size_t section_count=0,symbol_count=0,rela_count=0;
        char *decode_sections[]={elf_sections,NULL},*decode_symbols[]={elf_symbols,NULL},*decode_rela[]={elf_rela,NULL};
        ok=(native_image?native_object_frame(object_frames,"s",obj,header_receipt,section_frame,
                                             CAO_PROVIDER_SECTION_BYTES+1u,4u,CAO_PROVIDER_SECTION_LIMIT,&section_count):
                         section_table_frame(obj,header_receipt,section_frame,&section_count))&&
           step("Cao provider ELF section decoding",decode_sections,section_frame,section_receipt)&&
           verify_frame(section_receipt,section_count*CAO_PROVIDER_SECTION_RECORD+1u,0xa8);
        if(!ok)fputs("cao-native-build: provider section table rejected\n",stderr);
        else{
            ok=(native_image?native_object_frame(object_frames,"y",obj,section_receipt,symbol_frame,
                                                 CAO_PROVIDER_SYMBOL_BYTES+1u,2u,CAO_PROVIDER_SYMBOL_LIMIT,&symbol_count):
                             symbol_table_frame(obj,section_receipt,section_count,symbol_frame,&symbol_count))&&
               step("Cao provider ELF symbol decoding",decode_symbols,symbol_frame,symbol_receipt)&&
               verify_frame(symbol_receipt,symbol_count*CAO_PROVIDER_SYMBOL_RECORD+1u,0xa8);
            if(!ok)fputs("cao-native-build: provider symbol table rejected\n",stderr);
        }
        if(ok){
            ok=(native_image?native_object_frame(object_frames,"r",obj,section_receipt,rela_frame,
                                                 CAO_PROVIDER_RELA_BYTES+1u,0u,CAO_PROVIDER_RELA_LIMIT,&rela_count):
                             rela_table_frame(obj,section_receipt,section_count,rela_frame,&rela_count))&&
               step("Cao provider ELF RELA decoding",decode_rela,rela_frame,rela_receipt)&&
               verify_frame(rela_receipt,rela_count*CAO_PROVIDER_RELA_RECORD+1u,0xa8);
            if(!ok)fputs("cao-native-build: provider relocation table rejected\n",stderr);
        }
    }
    if(ok){
        char *build[]={cao,"build",native_image?"image-plan":"image-frame",native_image?decisions:seed,native_image?typed:seed_lock,image_frame,source,(char *)bind_input,(char *)builtin_input,(char *)builtin_lock,
                       (char *)provider_input,(char *)provider_lock,"--framed-objects",obj,(char *)object_lock,header_receipt,section_receipt,symbol_receipt,rela_receipt,provider_patch,provider_layout,native_image?provider_compose:"-",native_image?provider_entry:"-",native_image?provider_reloc_plan:"-",native_image?provider_owner:"-",NULL};
        char *binding_count[]={cao,"build","binding-count",native_image?decisions:seed,native_image?typed:seed_lock,image_frame,source,(char *)bind_input,(char *)builtin_input,(char *)builtin_lock,
                       (char *)provider_input,(char *)provider_lock,NULL};
        char *decode[]={source_decoder,NULL};
        char *fold[]={primitive_fold,NULL};
        char *check_structure[]={structure,NULL},*layout_code[]={layout,NULL};
        char *emit_machine[]={machine_writer,NULL};
        char *serialize[]={binding_writer,NULL};
        if(native_image){
            const char *roles[35]={cao,native_tools,native_lower,binding_writer,image_finalize,
                image_compiler,abi_records_tool,decisions,typed,image_frame,source,bind_input,
                builtin_input,builtin_lock,count,code,records,table,argv[2],query_plan_tool,query_source_tool,
                provider_input,provider_lock,obj,object_lock,header_receipt,section_receipt,
                symbol_receipt,rela_receipt,provider_patch,provider_layout,provider_compose,
                provider_entry,provider_reloc_plan,provider_owner};
            char *schedule_args[]={bound_schedule,NULL};
            ok=write_role_frame(schedule_frame,"CBP2",roles,builtin_only?21:35,!builtin_only)&&
               step("source-built Cao bound scheduler",schedule_args,schedule_frame,NULL);
        }else{
            ok=step("Cao source decoding and instruction expansion",decode,source_frame,events)&&
               primitive_shape(events)&&step("Cao primitive coalescing",fold,events,fused)&&
               step("read locked ABI binding count",binding_count,NULL,count)&&
               count_frame(count,fused,struct_frame)&&
               step("Cao application structure",check_structure,struct_frame,skeletal)&&
               step("Cao x86-64 loop layout",layout_code,skeletal,spans)&&
               install_loop_spans(skeletal,spans,plan)&&
               step("Cao x86-64 application code generation",emit_machine,plan,code)&&
               machine_shape(plan,code)&&
               step("locked ABI and image fragment preparation",build,code,records)&&
               step("Cao ABI tables serializer",serialize,records,table)&&
               install_abi_tables(image_frame,table)&&publish_bound(slot_writer,seed,image_frame,argv[2]);
        }
    }
    if(builtin_wire[0])unlink(builtin_wire);
    if(provider_wire[0])unlink(provider_wire);
    if(pinned_abi[0])unlink(pinned_abi);
    if(pinned_abi_lock[0])unlink(pinned_abi_lock);
    if(pinned_provider[0])unlink(pinned_provider);
    if(pinned_provider_lock[0])unlink(pinned_provider_lock);
    if(pinned_object_lock[0])unlink(pinned_object_lock);
    unlink(schedule_frame);unlink(bind_frame);unlink(bind_raw_words);unlink(bind_words);unlink(bind_checked);
    unlink(iq);unlink(imports);unlink(unsigned_decisions);unlink(decisions);
    unlink(object_schedule);unlink(object_identity_path);unlink(object_digest_path);
    unlink(lock_schedule);unlink(binding_schedule);unlink(builtin_id_path);unlink(provider_id_path);
    unlink(source_digest_path);unlink(builtin_digest_path);unlink(provider_digest_path);unlink(provider_text);
    unlink(query_frame);unlink(matched);unlink(type_frame);unlink(typed);
    unlink(seed);unlink(seed_lock);unlink(rela_frame);unlink(rela_receipt);unlink(symbol_frame);unlink(symbol_receipt);unlink(section_frame);unlink(section_receipt);unlink(header_frame);unlink(header_receipt);unlink(spans);unlink(skeletal);unlink(struct_frame);unlink(count);unlink(fused);unlink(events);unlink(source_frame);unlink(bindings);unlink(source);unlink(code);unlink(plan);unlink(table);unlink(records);unlink(image_frame);unlink(receipt);unlink(lock_frame);unlink(obj);unlink(frame);rmdir(scratch);
    return ok?0:1;
}
