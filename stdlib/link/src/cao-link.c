// SPDX-License-Identifier: MIT
// Symbolic UA1 calls lowered to ordinary hosted CVM2; no runtime opcode changes.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

extern void cao_link_sha256(const unsigned char *, size_t, unsigned char (*)[32]);
enum { INPUT=262144, WORDS=48, METHODS=512, SYMBOLS=512, CELLS=16384, MAX_LOWERED=4194304 };
enum { NOTHING, BYTES, SAME, U8, U16, I16, BOOL };
typedef struct { char *name; unsigned service, method, args[32], argc, result; } Contract;
typedef struct { char *name; unsigned type, start, size; } Symbol;
typedef struct { unsigned start, size, type; } Value;
typedef struct {
    Contract methods[METHODS];
    Symbol symbols[SYMBOLS];
    unsigned nm, ns, used, position, line, lowered;
    unsigned char *code;
    size_t size, cap;
    const char *file;
    int failed;
} Link;
static int err(Link *l, const char *why) {
    if (!l->failed) fprintf(stderr,"cao-link: %s:%u: %s\n",l->file,l->line,why);
    l->failed=1; return 0;
}
static int num(const char *s, unsigned max, unsigned *out) {
    unsigned n=0;
    if (!*s) return 0;
    for (;*s;++s) {
        unsigned d=(unsigned char)*s-'0';
        if (d>9 || d>max || n>(max-d)/10) return 0;
        n=n*10+d;
    }
    *out=n;return 1;
}
static int hex(unsigned char a) {
    if(a>='0'&&a<='9')return a-'0';
    if(a>='a'&&a<='f')return a-'a'+10;
    if(a>='A'&&a<='F')return a-'A'+10;
    return -1;
}
static int name(const char *s, int methods) {
    unsigned n=0;int nonempty=0;
    for (;*s;++s) {
        unsigned char a=(unsigned char)*s;
        if (++n>63) return 0;
        if (methods && (a=='.'||a=='-')) {if(!nonempty)return 0;nonempty=0;continue;}
        if ((a>='a'&&a<='z')||a=='_'||(nonempty&&a>='0'&&a<='9')) nonempty=1;
        else return 0;
    }
    return nonempty;
}
static unsigned kind(const char *s) {
    static const char *const names[]={"void","bytes","same","u8","u16","i16","bool"};
    for(unsigned i=0;i<sizeof names/sizeof *names;++i)if(!strcmp(s,names[i]))return i;
    return 99;
}
static unsigned tag(unsigned t) {
    static const unsigned types[]={0,0,0,1,2,3,8};
    return types[t];
}
static unsigned width(unsigned t){return t==U16||t==I16?2u:1u;}
static int version(const char *s) {
    unsigned dots=0,digits=0,n=0;
    for(;*s;++s) {
        if(++n>31)return 0;
        if(*s=='.'){if(!digits)return 0;digits=0;++dots;}
        else if(*s>='0'&&*s<='9')++digits;
        else return 0;
    }
    return dots==2&&digits;
}
static char *readfile(Link*l,const char *path,size_t *size) {
    l->file=path;l->line=0;
    FILE *f=fopen(path,"rb");
    if(!f){err(l,"cannot open input");return NULL;}
    char *s=malloc(INPUT+2u);
    if(!s){fclose(f);err(l,"out of memory");return NULL;}
    *size=fread(s,1,INPUT+1u,f);
    int bad=ferror(f);fclose(f);
    if(bad||*size>INPUT||memchr(s,0,*size)){free(s);err(l,"unreadable input, NUL, or size limit");return NULL;}
    s[*size]=0;return s;
}
static char *line(char **cursor) {
    if(!**cursor)return NULL;
    char *p=*cursor,*e=strchr(p,'\n');
    if(e){*e=0;*cursor=e+1;}else *cursor=p+strlen(p);
    return p;
}
static int split(char *s,char *words[WORDS]) {
    int n=0;
    while(*s){
        if(*s==' '||*s=='\t'||*s=='\r'){++s;continue;}
        if(*s=='#')break;
        if(n==WORDS)return -1;
        words[n++]=s;
        while(*s && *s!=' '&&*s!='\t'&&*s!='\r')++s;
        if(*s)*s++=0;
    }
    return n;
}
static Contract *find(Link*l,const char*s){
    for(unsigned i=0;i<l->nm;++i)if(!strcmp(l->methods[i].name,s))return &l->methods[i];
    return NULL;
}
static int manifest(Link*l,char *in,char **package,char **ver) {
    char *w[WORDS],*p=line(&in);
    l->line=1;
    if(!p||split(p,w)!=4||strcmp(w[0],"CAO-LIB-ABI")||strcmp(w[1],"1")||
       !name(w[2],1)||!version(w[3]))return err(l,"expected CAO-LIB-ABI 1 and package/version");
    *package=w[2];*ver=w[3];
    for(; (p=line(&in));) {
        ++l->line;int n=split(p,w);
        if(!n)continue;
        unsigned s,m;
        if(n!=5||!name(w[0],1)||!strchr(w[0],'.')||!num(w[1],65535,&s)||!s||
           !num(w[2],65535,&m)||!m||find(l,w[0])||l->nm==METHODS)
            return err(l,"invalid or duplicate method declaration");
        for(unsigned i=0;i<l->nm;++i)
            if(l->methods[i].service==s&&l->methods[i].method==m)return err(l,"duplicate route");
        Contract *a=&l->methods[l->nm++];
        a->name=w[0];a->service=s;a->method=m;a->result=kind(w[4]);
        if(a->result>BOOL)return err(l,"unknown result type");
        if(strcmp(w[3],"-")){
            char *q=w[3];
            for(;;){
                char *e=strchr(q,',');
                if(e)*e=0;
                unsigned t=kind(q);
                if(a->argc==32||t==SAME||t==NOTHING||t>BOOL)return err(l,"invalid argument type list");
                a->args[a->argc++]=t;
                if(!e)break;
                q=e+1;
            }
        }
        if(a->result==SAME && (a->argc!=1||a->args[0]!=BYTES))return err(l,"same requires one bytes argument");
    }
    return l->nm?1:err(l,"no methods");
}
static void digest(const char *s,size_t n,char out[65]) {
    static const char h[]="0123456789abcdef";unsigned char d[32];
    cao_link_sha256((const unsigned char *)s,n,&d);
    for(size_t i=0;i<sizeof d;++i){out[2*i]=h[d[i]>>4];out[2*i+1]=h[d[i]&15];}
    out[64]=0;
}
static int verify(Link*l,char *lock,const char *pkg,const char *ver,const char *hash) {
    char *w[WORDS],*p=line(&lock);
    l->line=1;
    if(!p||split(p,w)!=5||strcmp(w[0],"CAO-LINK-LOCK")||strcmp(w[1],"1")||
       strcmp(w[2],pkg)||strcmp(w[3],ver)||strcmp(w[4],hash)||*lock)
       return err(l,"lock does not match package, version and ABI SHA-256");
    return 1;
}
static void put(Link*l,unsigned b,unsigned cost) {
    if(l->failed)return;
    if(cost>MAX_LOWERED-l->lowered){err(l,"hosted CVM2 instruction budget exceeded");return;}
    if(l->size==l->cap){
        size_t n=l->cap?l->cap*2:1024;
        unsigned char *v=realloc(l->code,n);
        if(!v){err(l,"out of memory");return;}
        l->cap=n;l->code=v;
    }
    l->lowered+=cost;l->code[l->size++]=(unsigned char)b;
}
static void repeat(Link*l,unsigned b,unsigned times,unsigned cost){while(times--)put(l,b,cost);}
static void move(Link*l,unsigned pos) {
    unsigned diff=pos>=l->position?pos-l->position:l->position-pos;
    int right=pos>=l->position;
    repeat(l,right?0x22:0x21,diff/16,16);
    repeat(l,right?0x11:0x12,(diff%16)/8,8);
    repeat(l,right?0x03:0x04,diff%8,1);
    l->position=pos;
}
static void change(Link*l,unsigned value){
    int neg=value>128;
    unsigned n=neg?256-value:value;
    repeat(l,neg?0x0e:0x0d,n/16,16);
    repeat(l,neg?0x02:0x01,n%16,1);
}
static void literal(Link*l,unsigned value) {
    move(l,0);put(l,0x0a,1);change(l,value);put(l,0x06,1);
}
static void expect(Link*l,unsigned value) {
    // Return to scratch before every check. An invalid outgoing magic byte
    // aborts the unmodified hosted VM immediately on mismatched replies.
    move(l,0);put(l,0x17,2);change(l,(256-value)&255);
    put(l,0x07,1);put(l,0x0a,1);put(l,0x06,1);put(l,0x08,1);
}
static void packet(Link*l,unsigned s,unsigned m,unsigned size,int reply) {
    const unsigned size2=size+2;
    unsigned b[]={'C','U',1,0,s&255,s>>8,m&255,m>>8,size&255,(size>>8)&255,0,0,0,0};
    if(reply){b[8]=size2&255;b[9]=(size2>>8)&255;}
    for(unsigned i=0;i<(reply?14u:12u);++i){
        if(reply)expect(l,b[i]);else literal(l,b[i]);
    }
}
static Symbol *symbol(Link*l,const char*s){
    for(unsigned i=0;i<l->ns;++i)if(!strcmp(l->symbols[i].name,s))return &l->symbols[i];
    return NULL;
}
static int add_symbol(Link*l,char*s,unsigned t,unsigned size,unsigned *start) {
    if(!name(s,0)||symbol(l,s)||l->ns==SYMBOLS||size>CELLS-1-l->used)
        return err(l,"invalid or duplicate result name, or tape budget exceeded");
    *start=1+l->used;l->used+=size;
    l->symbols[l->ns++]=(Symbol){s,t,*start,size};
    return 1;
}
static int value(Link*l,char *arg,unsigned type,Value*v) {
    *v=(Value){0,0,0};
    if(*arg=='$'){
        char*s=arg+1,*p=strchr(s,':');unsigned off=0,len=0;
        if(p)*p=0;
        Symbol *ref=symbol(l,s);
        if(!ref)return err(l,"unknown result reference");
        if(p){
            char *q=strchr(p+1,':');
            if(!q)return err(l,"slice must be $name:offset:length");
            *q=0;
            if(!num(p+1,ref->size,&off)||!num(q+1,ref->size-off,&len))
                return err(l,"slice outside the result");
            v->type=BYTES;v->size=len;
        }else{v->type=ref->type;v->size=ref->size;}
        v->start=ref->start+off;
        if(type!=v->type && type!=NOTHING)return err(l,"argument type mismatch");
        return 1;
    }
    return err(l,"expected result reference");
}
static int argument(Link*l,char *word,unsigned type,Value*v){
    if(*word=='$')return value(l,word,type,v);
    *v=(Value){0,0,type};
    if(type==BYTES){
        if(strncmp(word,"hex:",4))return err(l,"expected hex:... or a bytes result");
        const char *p=word+4;size_t n=strlen(p);
        if(n%2||n/2>CELLS)return err(l,"invalid hex bytes length");
        for(size_t i=0;i<n;++i)if(hex((unsigned char)p[i])<0)return err(l,"invalid hex byte");
        v->size=(unsigned)(n/2);return 1;
    }
    unsigned a=0,neg=type==I16&&*word=='-';
    unsigned max=type==U8?255:type==BOOL?1:type==I16?32767+neg:65535;
    if(!num(word+neg,max,&a))return err(l,"invalid scalar literal or range");
    v->start=neg?(65536-a)&65535:a;v->size=width(type);return 1;
}
static void send(Link*l,const char *token,Value v,int tagged) {
    if(tagged && v.type>=U8)literal(l,tag(v.type));
    for(unsigned i=0;i<v.size;++i){
        if(*token=='$'){move(l,v.start+i);put(l,0x06,1);}
        else if(v.type==BYTES)literal(l,(unsigned)(hex((unsigned char)token[4+2*i])*16+hex((unsigned char)token[5+2*i])));
        else literal(l,(v.start>>(8*i))&255);
    }
}
static int receive(Link*l,char *output,unsigned t,unsigned n) {
    unsigned at=0;
    if(t!=NOTHING && !add_symbol(l,output,t,n,&at))return 0;
    if(t>=U8)expect(l,tag(t));
    for(unsigned i=0;i<n;++i){move(l,at+i);put(l,0x17,2);}
    return !l->failed;
}
static int call(Link*l,int count,char **w) {
    if(count<4)return err(l,"usage: call name args... -> result");
    Contract *c=find(l,w[1]);
    if(!c)return err(l,"method is not declared by the locked library");
    if(count!=(int)c->argc+4||strcmp(w[count-2],"->"))return err(l,"wrong argument count or missing ->");
    Value parts[256];char *tokens[256];
    unsigned np=0,req=0;
    for(unsigned i=0;i<c->argc;++i){
        char *token=w[i+2];
        for(;;){
            char *next=c->args[i]==BYTES?strchr(token,'+'):NULL;
            if(next)*next=0;
            if(np==256)return err(l,"too many byte fragments");
            if(!argument(l,token,c->args[i],&parts[np]))return 0;
            req+=parts[np].size+(c->args[i]>=U8);
            if(req>CELLS)return err(l,"request exceeds static limit");
            tokens[np++]=token;
            if(!next)break;
            token=next+1;
        }
    }
    char *out=w[count-1],*colon=strchr(out,':');
    unsigned t=c->result,n=0;
    if(t==BYTES){
        if(!colon)return err(l,"bytes result requires name:length");
        *colon++=0;
        if(!num(colon,CELLS-1,&n))return err(l,"invalid response length");
    }else if(colon)return err(l,"length override only applies to bytes results");
    if(t==SAME){t=BYTES;n=req;}
    else if(t>=U8)n=width(t);
    if(t==NOTHING&&strcmp(out,"-"))return err(l,"void calls must use -> -");
    packet(l,c->service,c->method,req,0);
    for(unsigned i=0;i<np;++i)send(l,tokens[i],parts[i],1);
    packet(l,c->service,c->method,n+(t>=U8),1);
    return receive(l,out,t,n);
}
static int compile(Link*l,char *in,const char*p,const char*v) {
    char *w[WORDS],*s;int imported=0;
    const unsigned char header[]={'C','V','M',2};
    for(unsigned i=0;i<4;++i)put(l,header[i],0);
    while((s=line(&in))){
        ++l->line;int n=split(s,w);
        if(n<0)return err(l,"too many fields");
        if(!n)continue;
        if(!imported){
            if(n!=3||strcmp(w[0],"import")||strcmp(w[1],p)||strcmp(w[2],v))
                return err(l,"import must match the locked package and version");
            imported=1;continue;
        }
        if(!strcmp(w[0],"call")){
            if(!call(l,n,w))return 0;
        }else if(!strcmp(w[0],"emit")){
            Value b;
            if(n!=2)return err(l,"usage: emit $result");
            if(!value(l,w[1],NOTHING,&b))return 0;
            packet(l,0,1,b.size,0);send(l,w[1],b,0);packet(l,0,1,0,1);
        }else if(!strcmp(w[0],"read")){
            unsigned q;
            if(n!=3||!num(w[2],CELLS-1,&q))return err(l,"usage: read name length");
            packet(l,0,2,4,0);
            for(unsigned i=0;i<4;++i)literal(l,(q>>(8*i))&255);
            packet(l,0,2,q,1);
            if(!receive(l,w[1],BYTES,q))return 0;
        }else return err(l,"unknown statement");
        if(l->failed)return 0;
    }
    if(!imported)return err(l,"missing import");
    put(l,255,0);
    return !l->failed;
}
int main(int argc,char **argv) {
#ifdef _WIN32
    if(_setmode(_fileno(stdout),_O_BINARY)==-1)return 2;
#endif
    if(argc==2&&!strcmp(argv[1],"--version"))return puts("cao-link 0.1.0 (hosted CVM2)")<0?2:0;
    int pin=argc==3&&!strcmp(argv[1],"lock");
    if(!pin && (argc!=5||strcmp(argv[1],"compile"))){
        fputs("usage: cao-link lock abi.tsv | cao-link compile abi.tsv abi.lock file.caolink\n",stderr);
        return 2;
    }
    Link *l=calloc(1,sizeof *l);
    if(!l)return 2;
    char *pkg=NULL,*ver=NULL,*abi=NULL,*lock=NULL,*input=NULL,hash[65];
    size_t n=0;
    int rc=1;
    if(!(abi=readfile(l,argv[2],&n)))goto done;
    digest(abi,n,hash);
    if(!manifest(l,abi,&pkg,&ver))goto done;
    if(pin){rc=printf("CAO-LINK-LOCK\t1\t%s\t%s\t%s\n",pkg,ver,hash)<0||fflush(stdout)?2:0;goto done;}
    if(!(lock=readfile(l,argv[3],&n))||!verify(l,lock,pkg,ver,hash))goto done;
    if(!(input=readfile(l,argv[4],&n))||!compile(l,input,pkg,ver))goto done;
    rc=fwrite(l->code,1,l->size,stdout)!=l->size||fflush(stdout)?2:0;
done:
    free(input);free(lock);free(abi);free(l->code);free(l);return rc;
}
