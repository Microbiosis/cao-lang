/* SPDX-License-Identifier: MIT
 * Linux-only harness for the fixed-import fixture PE files, not Windows.
 * Never point this executable at an untrusted PE.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#define MS __attribute__((ms_abi))
static MS intptr_t handles(int32_t n){return n==-10?0:n==-12?2:1;}
static MS int rd(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=read((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}
static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}
static MS void *alloc(void *p,size_t n,uint32_t type,uint32_t prot){(void)type;(void)prot;p=mmap(p,n,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);return p==MAP_FAILED?NULL:p;}
static MS void done(unsigned code){_exit(code);}
/* Optional file arguments for the built-in Cao bootstrap fixture only.
 * Translate the two test paths and the literal target, not a shell string. */
static uint16_t cmdline[]={'e','m','i','t',0};
static uint16_t strings[3][PATH_MAX];
static uint16_t *winargs[]={cmdline,NULL,NULL,NULL,NULL};
static int winargc=1;
static const char *source_path, *output_path;
static int created_output;
static MS uint16_t *cmd(void){return cmdline;}
static MS uint16_t **argv_w(uint16_t *line,int *n){
 if(line!=cmdline)_exit(116);
 *n=winargc;return winargs;
}
static MS intptr_t create(const uint16_t *p,uint32_t access,uint32_t share,
                         void *security,uint32_t mode,uint32_t attr,void *template){
 (void)share;(void)security;(void)attr;(void)template;
 if(winargc!=4)return -1;
 if(p==winargs[2]&&access==0x80000000&&mode==3)
   return open(source_path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(p==winargs[3]&&access==0x40000000&&mode==1){
   int fd=open(output_path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
   if(fd>=0)created_output=1;
   return fd;
 }
 return -1;
}
static MS int close_handle(intptr_t h){return h>2&&close((int)h)==0;}
static MS int delete_file(const uint16_t *p){return p==winargs[3]&&created_output&&unlink(output_path)==0;}
static MS int release(void *p,size_t n,uint32_t t){(void)p;(void)n;(void)t;return 1;}
static uint32_t u32(unsigned char *p){uint32_t v;memcpy(&v,p,4);return v;}
int main(int argc,char **argv){
 if(argc!=2&&argc!=5)return 110;
 if(argc==5){
   if((strcmp(argv[2],"win64")&&strcmp(argv[2],"--emit-native"))||argv[3][0]!='/'||argv[4][0]!='/')return 110;
   winargc=4;source_path=argv[3];output_path=argv[4];
   for(int i=0;i<3;i++){
     size_t len=strlen(argv[i+2]);
     if(len>=PATH_MAX)return 110;
     for(size_t j=0;j<len;j++){
       unsigned char ch=argv[i+2][j];
       if(ch<32||ch>126)return 110;
       strings[i][j]=ch;
     }
     winargs[i+1]=strings[i];
   }
 }
 FILE*f=fopen(argv[1],"rb"); if(!f)return 111;
 unsigned char*b=malloc(2097152);size_t n=fread(b,1,2097152,f);fclose(f);
 if(n<0x600||u32(b+0x3c)!=0x80||u32(b+0x80)!=0x4550)return 112;
 if(argc==5&&(u32(b+0xa8)!=0x2000||u32(b+0x84)!=0x00028664||u32(b+0x1c4)!=0x600))return 112;
 unsigned char*m=mmap((void*)0x400000,0x200000,7,MAP_FIXED_NOREPLACE|MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(m==MAP_FAILED)return 113;
 for(unsigned off=0x188;off<=0x1b0;off+=40){
   uint32_t va=u32(b+off+12),size=u32(b+off+16),src=u32(b+off+20);
   if(src>n||size>n-src||va>0x200000||size>0x200000-va)return 114;
   memcpy(m+va,b+src,size);
 }
 void *stubs[]={handles,rd,wr,alloc,release,done};
 memcpy(m+0x1080,stubs,sizeof stubs);
 if(u32(b+0xa8)==0x2000){
   void *call=cmd,*parse=argv_w;
   void *files[]={create,close_handle,delete_file};
   memcpy(m+0x10b8,files,sizeof files);
   memcpy(m+0x10b0,&call,sizeof call);
   memcpy(m+0x1110,&parse,sizeof parse);
 }
 ((void(MS *)(void))(m+u32(b+0xa8)))();
 return 115;
}
