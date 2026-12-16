// SPDX-License-Identifier: MIT
#define _POSIX_C_SOURCE 200809L
#define CAO_EMBED_NORMALIZER 1
#include "elf-symbol-normalize.c"
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

enum { IMAGE_MAX=16*1024*1024, PAGE=4096, RECEIPT_MAX=17*MAX_RECORDS+1, MAX_CODE_SECTIONS=8192 };
typedef struct {
    uint32_t off[MAX_SECTIONS],size[MAX_SECTIONS];
    uint16_t align[MAX_SECTIONS];
} Object;

static int run_tool(const char *path,const uint8_t *src,size_t src_n,uint8_t *dst,size_t cap,size_t *got){
    FILE *in=tmpfile(),*out=tmpfile();
    int bad=1;
    if(!in||!out)goto done;
    if(fwrite(src,1,src_n,in)!=src_n||fflush(in)||fseek(in,0,SEEK_SET))goto done;
    pid_t pid=fork();
    if(pid<0)goto done;
    if(!pid){
        if(dup2(fileno(in),STDIN_FILENO)<0||dup2(fileno(out),STDOUT_FILENO)<0)_exit(126);
        const int a=fileno(in),b=fileno(out);
        if(a>STDERR_FILENO)close(a);
        if(b>STDERR_FILENO)close(b);
        char *const args[]={(char *)path,NULL};
        execv(path,args);
        _exit(127);
    }
    int status;
    pid_t w;
    do{w=waitpid(pid,&status,0);}while(w<0&&errno==EINTR);
    if(w<0||!WIFEXITED(status)||WEXITSTATUS(status)||fseek(out,0,SEEK_SET))goto done;
    *got=fread(dst,1,cap,out);
    bad=ferror(out)||(*got==cap&&fgetc(out)!=EOF);
done:
    if(in)fclose(in);
    if(out)fclose(out);
    return bad;
}
static int write_image(const uint8_t *img,size_t n,const char *dest){
    int fd=open(dest,O_WRONLY|O_CREAT|O_EXCL,0644);
    if(fd<0)return fail(dest,"new output required");
    FILE *f=fdopen(fd,"wb");
    int bad=1;
    if(!f)close(fd);
    else{
        bad=fwrite(img,1,n,f)!=n||fflush(f)||fchmod(fd,0755);
        if(fclose(f))bad=1;
    }
    if(bad){unlink(dest);return fail(dest,"could not write executable");}
    return 0;
}
static int coord(const Object *obj,unsigned n,const uint8_t *p,unsigned width,uint32_t *where){
    if(!p[0]||p[0]>n||!p[1]||p[1]>=MAX_SECTIONS)return 1;
    const Object *o=obj+p[0]-1;
    const uint32_t at=u32(p+2);
    if(!o->off[p[1]]||!span(at,width,o->size[p[1]]))return 1;
    *where=o->off[p[1]]+at;return 0;
}
static int collect(const char *path,uint8_t *elf,uint8_t oid,Table *table,Object *o,uint8_t *img,size_t *used){
    FILE *f=fopen(path,"rb");
    if(!f)return fail(path,"cannot open object");
    const size_t n=fread(elf,1,MAX_BYTES+1u,f);
    const int bad=ferror(f);fclose(f);
    if(bad||n>MAX_BYTES)return fail(path,"invalid size or read failure");
    if(decode(table,path,oid,elf,n))return 1;
    const unsigned ns=u16(elf+60);const uint64_t shoff=u64(elf+40);
    for(unsigned i=1;i<ns;++i){
        const uint8_t *s=elf+shoff+64u*i;
        if(u32(s+4)!=SH_PROGBITS||u64(s+8)!=6||!u64(s+32))continue;
        const uint64_t sa=u64(s+48);
        const size_t align=sa?(size_t)sa:1;
        const size_t len=(size_t)u64(s+32);
        if(sa>PAGE)return fail(path,"RX section alignment exceeds page size");
        const size_t at=*used;
        if(!span(at,len,IMAGE_MAX))return fail(path,"image exceeds output bound");
        memcpy(img+at,elf+u64(s+24),len);
        o->off[i]=(uint32_t)at;o->size[i]=(uint32_t)len;o->align[i]=(uint16_t)align;*used=at+len;
    }
    return 0;
}
static int place_sections(const char *layout,Object *objects,unsigned n,const uint8_t *raw,
                          uint8_t *img,size_t *used) {
    uint8_t frame[3+6*MAX_CODE_SECTIONS+1],out[4*MAX_CODE_SECTIONS+6];
    unsigned count=0;size_t pos=3;
    frame[2]=0xa6;
    for(unsigned i=0;i<n;i++)for(unsigned j=1;j<MAX_SECTIONS;j++){
        const Object *o=objects+i;
        if(!o->size[j])continue;
        if(count==MAX_CODE_SECTIONS)return fail(layout,"too many RX sections");
        frame[pos++]=(uint8_t)o->align[j];
        frame[pos++]=(uint8_t)(o->align[j]>>8);
        put32(frame+pos,o->size[j]);pos+=4;count++;
    }
    frame[0]=(uint8_t)count;frame[1]=(uint8_t)(count>>8);frame[pos++]=0xa7;
    size_t got=0;
    if(!count||run_tool(layout,frame,pos,out,sizeof out,&got)||got!=4u*count+5||
       out[got-1]!=0xa8)return fail(layout,"incomplete section layout");
    const uint32_t total=u32(out+4u*count);
    if(total<PAGE||total>IMAGE_MAX)return fail(layout,"invalid result size");
    uint32_t end=PAGE;pos=0;
    for(unsigned i=0;i<n;i++)for(unsigned j=1;j<MAX_SECTIONS;j++){
        Object *o=objects+i;
        if(!o->size[j])continue;
        const uint32_t at=u32(out+pos);pos+=4;
        if(at<end||at%o->align[j]||!span(at,o->size[j],total))
            return fail(layout,"invalid section placement");
        memcpy(img+at,raw+o->off[j],o->size[j]);
        o->off[j]=at;end=at+o->size[j];
    }
    if(end!=total)return fail(layout,"invalid terminal offset");
    *used=total;return 0;
}
static int render_image(const char *writer,uint8_t *img,size_t used,uint32_t entry,const char *dest,
                        uint8_t *result) {
    size_t n=used-PAGE,relative=entry-PAGE;
    if(n>0xffffffu||entry<PAGE||entry>=used)return fail(writer,"invalid entry or payload size");
    uint8_t *frame=img+PAGE-7;
    for(unsigned i=0;i<3;i++){
        frame[i]=(uint8_t)(n>>(8*i));
        frame[3+i]=(uint8_t)(relative>>(8*i));
    }
    frame[6]=0xa6;frame[7+n]=0xa7;
    size_t got=0;
    if(run_tool(writer,frame,8+n,result,IMAGE_MAX+2u,&got)||got!=used+1||result[got-1]!=0xa8)
        return fail(writer,"incomplete ELF output");
    return write_image(result,used,dest);
}
static int link_elf(int argc,char **argv,uint8_t *elf,uint8_t *img,uint8_t *raw,uint8_t *result){
    const unsigned n=(unsigned)(argc-7);
    Object objects[MAX_OBJECTS]={0};
    Table table={0};size_t used=0;
    for(unsigned i=0;i<n;++i)
        if(collect(argv[i+7],elf,(uint8_t)(i+1),&table,objects+i,raw,&used))return 1;
    if(place_sections(argv[3],objects,n,raw,img,&used))return 1;
    uint32_t entry=0;
    unsigned refs=0;
    for(unsigned i=0;i<table.n;++i){
        const Record *r=table.records+i;
        if(r->kind==2){++refs;continue;}
        if(strcmp(r->name,argv[5]))continue;
        if(entry)return fail(argv[5],"entry is multiply defined");
        entry=objects[r->object-1].off[r->section]+r->offset;
    }
    if(!entry)return fail(argv[5],"entry symbol is undeclared");
    uint8_t norm[3+MAX_RECORDS*44],resolved[RECEIPT_MAX+1];
    size_t len=encode_table(&table,norm),got=0;
    if(!len||run_tool(argv[1],norm,len,resolved,sizeof resolved,&got)||
       got!=17u*refs+1||resolved[got-1]!=0xa8)
        return fail(argv[1],"invalid/incomplete symbol resolution receipt");
    if(refs){
        uint8_t calc[3+MAX_RECORDS*12],patch[4*MAX_RECORDS+2];
        uint32_t sites[MAX_RECORDS];
        size_t at=0;unsigned ri=0;
        calc[at++]=(uint8_t)refs;calc[at++]=0xa6;
        for(unsigned i=0;i<table.n;++i){
            const Record *r=table.records+i;
            if(r->kind!=2)continue;
            const uint8_t *row=resolved+ri*17u;
            uint32_t p,s;
            if(row[0]!=r->object||row[1]!=r->section||u32(row+2)!=r->offset||
               row[6]!=r->reloc||u32(row+7)!=r->addend||
               coord(objects,n,row,4,&p)||coord(objects,n,row+11,1,&s))
                return fail(argv[1],"symbol receipt does not match relocation or section");
            sites[ri++]=p;
            put32(calc+at,s);put32(calc+at+4,p);put32(calc+at+8,r->addend);at+=12;
        }
        calc[at++]=0xa7;
        if(run_tool(argv[2],calc,at,patch,sizeof patch,&got)||
           got!=4u*refs+1||patch[got-1]!=0xa8)
            return fail(argv[2],"invalid/incomplete rel32 patch receipt");
        for(unsigned i=0;i<refs;++i)memcpy(img+sites[i],patch+4u*i,4);
    }
    return render_image(argv[4],img,used,entry,argv[6],result);
}
int main(int argc,char **argv){
    if(argc<8||argc>7+MAX_OBJECTS){
        fputs("usage: elf-rx-link PATH_TO_RESOLVER PATH_TO_REL32 PATH_TO_LAYOUT PATH_TO_WRITER ENTRY NEW_ELF OBJECT.o ...\n",stderr);
        return 2;
    }
    uint8_t *elf=malloc(MAX_BYTES+1u),*img=calloc(IMAGE_MAX+1u,1);
    uint8_t *raw=malloc(IMAGE_MAX),*result=malloc(IMAGE_MAX+2u);
    int rc=elf&&img&&raw&&result?link_elf(argc,argv,elf,img,raw,result):fail("<memory>","allocation failed");
    free(elf);free(img);free(raw);free(result);return rc;
}
