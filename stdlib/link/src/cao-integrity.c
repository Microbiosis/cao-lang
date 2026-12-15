// SPDX-License-Identifier: MIT
#include "cao-sha.h"
#include <stdio.h>
#include <string.h>

static int hash_file(const char *path,char hex[65]) {
    FILE *f=fopen(path,"rb");
    if(!f)return 1;
    unsigned char buf[16384];
    CaoSha256 h;
    cao_sha256_init(&h);
    size_t n;
    while((n=fread(buf,1,sizeof buf,f))!=0)cao_sha256_update(&h,buf,n);
    int bad=ferror(f);
    if(fclose(f)||bad)return 1;
    cao_sha256_hex(&h,hex);
    return 0;
}
static int hexchar(unsigned c) {return (c>='0'&&c<='9')||(c>='a'&&c<='f');}
static int manifest_path(const char *p) {
    if(p[0]!='.'||p[1]!='/')return 0;
    for(p+=2;;){
        const char *start=p;
        while(*p&&*p!='/'){
            unsigned char c=(unsigned char)*p++;
            if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||
                 c=='_'||c=='-'||c=='.'))return 0;
        }
        size_t n=(size_t)(p-start);
        /* A trailing dot has alias semantics on Windows. */
        if(!n||p[-1]=='.')return 0;
        if(!*p)return 1;
        ++p;
    }
}
static int verify_dist(const char *manifest) {
    FILE *f=fopen(manifest,"rb");
    if(!f){fprintf(stderr,"cao: cannot open checksum manifest: %s\n",manifest);return 1;}
    char line[1024],hex[65];
    size_t n=0,count=0;
    int c,bad=0;
    while((c=fgetc(f))!=EOF){
        if(c!='\n'){
            if(!c||n==sizeof line-1){bad=1;break;}
            line[n++]=(char)c;continue;
        }
        /* Exactly: lowercase hash, two ASCII spaces, relative path, LF. */
        line[n]=0;
        if(n<69||line[64]!=' '||line[65]!=' '||!manifest_path(line+66)){bad=1;break;}
        for(unsigned i=0;i<64;++i)if(!hexchar((unsigned char)line[i])){bad=1;break;}
        if(bad)break;
        if(hash_file(line+66,hex)||memcmp(line,hex,64)){
            fprintf(stderr,"cao: file missing, unreadable or changed: %s\n",line+66);
            fclose(f);return 1;
        }
        ++count;n=0;
    }
    if(ferror(f))bad=1;
    if(fclose(f)||bad||n||!count){fputs("cao: invalid checksum manifest\n",stderr);return 1;}
    return printf("Verified %zu files\n",count)<0||fflush(stdout)?2:0;
}
int cao_integrity_command(int argc,char **argv) {
    if(argc<2)return -1;
    int check=!strcmp(argv[1],"verify-dist");
    if(!check&&strcmp(argv[1],"sha256"))return -1;
    if(argc!=3){fputs("usage: cao sha256 FILE | cao verify-dist SHA256SUMS\n",stderr);return 2;}
    if(check)return verify_dist(argv[2]);
    char hex[65];
    if(hash_file(argv[2],hex)){fprintf(stderr,"cao: cannot hash %s\n",argv[2]);return 1;}
    return puts(hex)<0||fflush(stdout)?2:0;
}
