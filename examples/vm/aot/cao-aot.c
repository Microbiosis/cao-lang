/* Compile the pure Cao implementation to straight-line native C control flow.
 * Only generic Cao peepholes; no knowledge of CVM2 registers or protocol.
 * clang/zig/cc then emits an ordinary executable; the VM does not dispatch
 * an array of host operations at runtime.
 * SPDX-License-Identifier: MIT
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <limits.h>

enum { LIMIT=8*1024*1024, MAXPAIR=64, MAX_DELTA=1<<20 };
typedef struct {char opcode; int n; size_t match;} Op;
typedef struct {int off,by;} Term;
typedef struct {char key[9],lowering[130];} Rule;
static Rule rules[36];
static Op *ops;
static size_t used,capacity;
static void die(const char *s){fprintf(stderr,"cao-aot: %s\n",s);exit(2);}
static void read_table(const char *filename){
 FILE *f=fopen(filename,"rb");if(!f)die("cannot open opcode table");
 char line[256];if(!fgets(line,sizeof line,f)||strncmp(line,"opcode\tpair\tlowering",19))die("invalid opcode table header");
 for(unsigned i=0;i<36;++i){
  if(!fgets(line,sizeof line,f))die("missing opcode");
  char *p=strchr(line,'\t');if(!p)die("bad opcode row");*p++=0;
  char *end;unsigned long code=strtoul(line,&end,16);
  if(*end||code!=i+1)die("opcode order");
  char *q=strchr(p,'\t');if(!q)die("bad opcode row");*q++=0;
  q[strcspn(q,"\r\n")]=0;
  if(!*p||strlen(p)>8||!*q||strlen(q)>129||strspn(q,"+-<>[],.NZ")!=strlen(q))die("bad encoding");
  for(unsigned j=0;j<i;++j)if(!strcmp(p,rules[j].key))die("duplicate pair");
  strcpy(rules[i].key,p);strcpy(rules[i].lowering,q);
 }
 if(fgetc(f)!=EOF||ferror(f))die("extra opcode table content");
 fclose(f);
}
static int layout(int c){return c==' '||c=='\t'||c=='\r'||c=='\n';}
static size_t glyph(FILE *f,int lead,char *p){
 unsigned n;
 if(lead>=0xc2&&lead<=0xdf)n=2;
 else if(lead>=0xe0&&lead<=0xef)n=3;
 else die("expected a Cao glyph");
 p[0]=(char)lead;
 for(unsigned i=1;i<n;++i){
  int c=fgetc(f);if(c<0x80||c>0xbf)die("truncated or split UTF-8 glyph");
  p[i]=(char)c;
 }
 return n;
}
static void push(char c){
 int v=0;
 if(c=='<'||c=='>'){v=c=='>'?1:-1;c='M';}
 else if(c=='+'||c=='-'){v=c=='+'?1:-1;c='A';}
 if(v&&used&&ops[used-1].opcode==c){
  if(ops[used-1].n>=INT_MAX-1||ops[used-1].n<=INT_MIN+1)die("instruction run too large");
  ops[used-1].n+=v;return;
 }
 if(used==LIMIT)die("build-time instruction budget");
 if(used==capacity){
  capacity=capacity?capacity*2:1024;
  Op *next=realloc(ops,capacity*sizeof(*ops));if(!next)die("out of memory");ops=next;
 }
 ops[used++]=(Op){c,v,SIZE_MAX};
}
static void read_source(const char *filename){
 FILE *f=fopen(filename,"rb");if(!f)die("cannot open Cao source");
 int c;while((c=fgetc(f))!=EOF){
  if(layout(c))continue;
  char pair[9];size_t n=glyph(f,c,pair);
  n+=glyph(f,fgetc(f),pair+n);pair[n]=0;
  unsigned i;
  for(i=0;i<36;++i)if(!strcmp(pair,rules[i].key))break;
  if(i==36)die("undefined or split Cao pair");
  for(const char *p=rules[i].lowering;*p;++p)push(*p);
 }
 if(ferror(f))die("read failed");
 fclose(f);
 size_t n=0;
 for(size_t i=0;i<used;++i){
  if((ops[i].opcode=='A'||ops[i].opcode=='M')&&!ops[i].n)continue;
  ops[n++]=ops[i];
 }
 used=n;
 /* Link bracket pairs before writing any output. */
 size_t hi=SIZE_MAX;
 for(size_t i=0;i<used;++i){
  if(ops[i].opcode=='['){ops[i].match=hi;hi=i;}
  else if(ops[i].opcode==']'){
   if(hi==SIZE_MAX)die("unpaired loop close");
   size_t prev=ops[hi].match;ops[i].match=hi;ops[hi].match=i;hi=prev;
  }
 }
 if(hi!=SIZE_MAX)die("unpaired loop open");
}
static int accumulate(int *a,int b){
 if(b>MAX_DELTA||b< -MAX_DELTA||*a+b>MAX_DELTA||*a+b< -MAX_DELTA)return 0;
 *a+=b;return 1;
}
static int affine(size_t first,size_t end,int *delta,Term *p,size_t *count){
 *delta=0;*count=0;
 for(size_t i=first;i<end;++i){
  const Op o=ops[i];
  if(o.opcode=='M'){if(!accumulate(delta,o.n))return 0;}
  else if(o.opcode=='A'){
   size_t k=0;
   while(k<*count&&p[k].off<*delta)++k;
   if(k==*count||p[k].off!=*delta){
    if(*count==MAXPAIR)return 0;
    memmove(p+k+1,p+k,(*count-k)*sizeof(*p));p[k]=(Term){*delta,0};++*count;
   }
   if(!accumulate(&p[k].by,o.n))return 0;
  }else return 0;
 }
 return 1;
}
static int moving_copy(size_t first,size_t end,int *stride,int *offset){
 size_t i=first;*offset=0;
 while(i<end&&ops[i].opcode=='M'){if(!accumulate(offset,ops[i++].n))return 0;}
 if(i==end||ops[i].opcode!='['||ops[i].match>=end||*offset%16==0)return 0;
 size_t inner=ops[i].match;*stride=*offset;
 for(size_t j=inner+1;j<end;++j){
  if(ops[j].opcode!='M'||!accumulate(stride,ops[j].n))return 0;
 }
 if(*stride!=16&&*stride!=-16)return 0;
 Term t[MAXPAIR];size_t n;int delta;
 if(!affine(i+1,inner,&delta,t,&n)||delta||n!=2)return 0;
 int dec=0,inc=0;
 for(size_t j=0;j<n;++j){
  if(t[j].off==0&&t[j].by==-1)dec=1;
  if(t[j].off==*stride&&t[j].by==1)inc=1;
 }
 return dec&&inc;
}
static void generate(void){
 puts("/* Generated from Cao source by cao-aot. Do not edit. */");
 for(size_t i=0;i<used;++i)switch(ops[i].opcode){
 case '[':{
  size_t end=ops[i].match;
  if(end==i+2&&ops[i+1].opcode=='M'){printf("p=seek(p,%d);\n",ops[i+1].n);i=end;break;}
  int delta,unit=0;Term t[MAXPAIR];size_t n=0;
  if(affine(i+1,end,&delta,t,&n)&&delta==0){
   for(size_t k=0;k<n;++k)if(t[k].off==0)unit=t[k].by;
  }
  if(unit==1||unit==-1){
   printf("{uint8_t n=(uint8_t)(get(p)*(%d));if(n){\n",-unit);
   for(size_t k=0;k<n;++k)if(t[k].off&&t[k].by)
    printf("add(p+(%d),n*(%d));\n",t[k].off,t[k].by);
   puts("put(p,0);}}");i=end;break;
  }
  int stride,offset;
  if(moving_copy(i+1,end,&stride,&offset)){printf("p=transfer(p,%d,%d);\n",stride,offset);i=end;break;}
  puts("while(get(p)){");break;
 }
 case ']':puts("}");break;
 case 'M':printf("p=shift(p,%d);\n",ops[i].n);break;
 case 'A':{unsigned n=(uint8_t)ops[i].n;printf("add(p,%d);\n",n<128?(int)n:(int)n-256);break;}
 case 'Z':puts("put(p,0);");break;
 case ',':puts("read_into(p);");break;
 case '.':puts("byte_out(p);");break;
 case 'N':puts("number_out(p);");break;
 default:die("unknown lowered operation");
 }
}
int main(int argc,char *argv[]){
 if(argc!=3)die("usage: cao-aot source.cao opcodes.tsv");
 read_table(argv[2]);read_source(argv[1]);generate();free(ops);
 return fflush(stdout)!=0||ferror(stdout);
}
