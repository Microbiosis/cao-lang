// SPDX-License-Identifier: MIT
/* Temporary native input boundary for the pure Cao symbol resolver. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { MAX_BYTES=1024*1024, MAX_SECTIONS=255, MAX_OBJECTS=32, MAX_RECORDS=255 };
enum { SH_NULL, SH_PROGBITS, SH_SYMTAB, SH_STRTAB, SH_RELA, SH_HASH, SH_DYNAMIC,
       SH_NOTE, SH_NOBITS, SH_REL, SH_SHLIB, SH_DYNSYM };
typedef struct {
    uint64_t at,size,flags,align,stride;
    uint32_t name,type,link,info;
} Section;
typedef struct {
    char name[32];
    uint8_t kind,object,section,reloc;
    uint32_t offset,addend;
} Record;
typedef struct {
    Record records[MAX_RECORDS];
    unsigned n;
} Table;

static uint16_t u16(const uint8_t *p){return (uint16_t)(p[0]|((uint16_t)p[1]<<8));}
static uint32_t u32(const uint8_t *p){
    return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static uint64_t u64(const uint8_t *p){return u32(p)|((uint64_t)u32(p+4)<<32);}
static void put32(uint8_t *p,uint32_t x){for(unsigned i=0;i<4;++i)p[i]=(uint8_t)(x>>(8*i));}
static int span(uint64_t at,uint64_t size,size_t n){return at<=n&&size<=n-at;}
static int disjoint(uint64_t a,uint64_t n,uint64_t b,uint64_t m){return !n||!m||a+n<=b||b+m<=a;}
static int fail(const char *path,const char *reason){
    fprintf(stderr,"cao elf-symbols: %s: %s\n",path,reason);return 1;
}
static int table_string(const uint8_t *elf,const Section *s,uint32_t off,
                        const char **str,size_t *len){
    if(off>=s->size)return 1;
    const uint8_t *a=elf+s->at+off;
    const uint8_t *end=memchr(a,0,(size_t)(s->size-off));
    if(!end)return 1;
    *str=(const char*)a;*len=(size_t)(end-a);return 0;
}
static int rx(const Section *s){return s->type==SH_PROGBITS&&s->flags==6&&s->size;}
static int push(Table *t,const char *str,size_t size,uint8_t kind,uint8_t object,
                uint8_t section,uint32_t offset,uint8_t reloc,uint32_t addend){
    if(!size||size>31||t->n==MAX_RECORDS)return 1;
    for(size_t i=0;i<size;++i)
        if((unsigned char)str[i]<33||(unsigned char)str[i]>126)return 1;
    if(kind==2)for(unsigned i=0;i<t->n;++i){
        const Record *r=t->records+i;
        if(r->kind==2&&r->object==object&&r->section==section&&
            !disjoint(r->offset,4,offset,4))return 1;
    }
    Record *r=t->records+t->n++;
    memcpy(r->name,str,size);r->name[size]=0;
    r->kind=kind;r->object=object;r->section=section;r->reloc=reloc;
    r->offset=offset;r->addend=addend;return 0;
}

static int decode(Table *t,const char *path,uint8_t oid,const uint8_t *elf,size_t n){
    if(n<64||memcmp(elf,"\177ELF\2\1\1\0\0",9)||
       u16(elf+16)!=1||u16(elf+18)!=62||u32(elf+20)!=1||
       u64(elf+24)||u64(elf+32)||u32(elf+48)||u16(elf+52)!=64||
       u16(elf+56)||u16(elf+58)!=64)return fail(path,"expected x86-64 little-endian ELF64 ET_REL");
    const unsigned ns=u16(elf+60),strings=u16(elf+62);
    const uint64_t shoff=u64(elf+40);
    if(ns<4||ns>MAX_SECTIONS||!strings||strings>=ns||shoff<64||
       (shoff&7)||!span(shoff,ns*64u,n))return fail(path,"invalid section table bounds");
    Section sections[MAX_SECTIONS]={0};
    unsigned symbols=0,code=0;
    for(unsigned i=0;i<ns;++i){
        Section *s=sections+i;const uint8_t *p=elf+shoff+i*64u;
        *s=(Section){u64(p+24),u64(p+32),u64(p+8),u64(p+48),u64(p+56),
                    u32(p),u32(p+4),u32(p+40),u32(p+44)};
        if(u64(p+16)||(s->align&&(s->align&(s->align-1))))
            return fail(path,"invalid section address or alignment");
        if(!i){
            for(unsigned b=0;b<64;++b)if(p[b])return fail(path,"invalid null section");
            continue;
        }
        if(s->type==SH_NULL||s->type==SH_REL||s->type==SH_DYNSYM||s->type==SH_DYNAMIC||
           s->type==17||s->type==18||s->type==19)
            return fail(path,"unsupported section type");
        if(s->type!=SH_NOBITS){
            if(!span(s->at,s->size,n)||(s->size&&(s->at<64||
                (s->align&&s->at%s->align)||!disjoint(s->at,s->size,shoff,ns*64u))))
                return fail(path,"section data outside the file, misaligned or overlapping table");
            for(unsigned j=1;j<i;++j){
                const Section *q=sections+j;
                if(q->type!=SH_NOBITS&&!disjoint(s->at,s->size,q->at,q->size))
                    return fail(path,"overlapping file-backed sections");
            }
        }
        if((s->flags&2)&&s->size&&!rx(s))return fail(path,"only nonempty RX PROGBITS allocation is supported");
        if(rx(s))++code;
        if(s->type==SH_SYMTAB){
            if(symbols)return fail(path,"multiple symbol tables");
            symbols=i;
        }
    }
    if(!code||!symbols||sections[strings].type!=SH_STRTAB)
        return fail(path,"missing RX code, symbol table or section string table");
    const Section *sy=sections+symbols,*shstr=sections+strings;
    if(sy->stride!=24||sy->size<48||sy->size%24u||!sy->link||sy->link>=ns||
       sections[sy->link].type!=SH_STRTAB||!sy->info||sy->info>sy->size/24u)
        return fail(path,"invalid symbol table headers");
    const Section *str=sections+sy->link;
    if(!str->size||!shstr->size||elf[str->at]||elf[str->at+str->size-1]||
       elf[shstr->at]||elf[shstr->at+shstr->size-1])
        return fail(path,"invalid string table terminators");
    for(unsigned i=1;i<ns;++i){
        const char *ignored;size_t sz;
        if(table_string(elf,shstr,sections[i].name,&ignored,&sz))
            return fail(path,"invalid section name offset");
    }
    const uint32_t count=(uint32_t)(sy->size/24u);
    const uint8_t *symtab=elf+sy->at;
    for(unsigned b=0;b<24;++b)if(symtab[b])return fail(path,"invalid null symbol");
    for(uint32_t i=1;i<count;++i){
        const uint8_t *s=symtab+i*24u;
        const unsigned bind=s[4]>>4,type=s[4]&15,idx=u16(s+6);
        const uint64_t val=u64(s+8),size=u64(s+16);
        const char *name;size_t name_n;
        if(table_string(elf,str,u32(s),&name,&name_n)||(bind==0)!=(i<sy->info)||s[5]>3)
            return fail(path,"bad symbol string, visibility or binding order");
        if(bind==0){
            if(!idx||(idx>=ns&&idx!=0xfff1u))
                return fail(path,"unsupported local symbol section");
            continue;
        }
        if(bind!=1||s[5]||(type!=0&&type!=2)||!name_n||name_n>31)
            return fail(path,"only short default-visible strong function/NOTYPE symbols are supported");
        if(!idx){
            if(val||size)return fail(path,"undefined symbol carries address or size");
        }else{
            if(idx>=ns||!rx(sections+idx)||val>=sections[idx].size||
               !span(val,size,(size_t)sections[idx].size))
                return fail(path,"export is outside its executable section");
            if(push(t,name,name_n,1,oid,(uint8_t)idx,(uint32_t)val,0,0))
                return fail(path,"unsupported export name or record limit");
        }
    }
    for(unsigned i=1;i<ns;++i){
        const Section *r=sections+i;
        if(r->type!=SH_RELA)continue;
        if(r->stride!=24||r->size%24u||r->link!=symbols||!r->info||r->info>=ns||
           !rx(sections+r->info)||r->flags&~UINT64_C(64))
            return fail(path,"invalid RELA section link, entry size or destination");
        for(uint64_t off=0;off<r->size;off+=24){
            const uint8_t *p=elf+r->at+off;
            const uint64_t at=u64(p),tag=u64(p+8),add=u64(p+16);
            const uint32_t si=(uint32_t)(tag>>32),typ=(uint32_t)tag;
            const uint32_t sign=(uint32_t)add;
            const uint64_t extended=(sign>>31)?UINT64_C(0xffffffff00000000)|sign:sign;
            if(!si||si>=count||(typ!=2&&typ!=4)||extended!=add||
               !span(at,4,(size_t)sections[r->info].size))
                return fail(path,"bad relocation symbol index, type, addend or patch extent");
            const uint8_t *s=symtab+si*24u;
            const char *name;size_t name_n;
            if((s[4]>>4)!=1||table_string(elf,str,u32(s),&name,&name_n))
                return fail(path,"RELA targets an unsupported local/unnamed symbol");
            if(push(t,name,name_n,2,oid,(uint8_t)r->info,(uint32_t)at,(uint8_t)typ,sign))
                return fail(path,"overlapping patch, bad relocation name or record limit");
        }
    }
    return 0;
}

static int order(const void *lhs,const void *rhs){
    const Record *a=lhs,*b=rhs;
    int v=strcmp(a->name,b->name);if(v)return v;
    if(a->kind!=b->kind)return (int)a->kind-(int)b->kind;
    if(a->object!=b->object)return (int)a->object-(int)b->object;
    if(a->section!=b->section)return (int)a->section-(int)b->section;
    return a->offset<b->offset?-1:a->offset>b->offset;
}
static size_t encode_table(Table *t,uint8_t frame[3+MAX_RECORDS*44]){
    if(!t->n)return 0;
    qsort(t->records,t->n,sizeof(Record),order);
    /* A validated object set is assembled completely before exposing a frame. */
    size_t n=0;
    frame[n++]=(uint8_t)t->n;frame[n++]=0xa6;
    for(unsigned i=0;i<t->n;++i){
        const Record *r=t->records+i;
        frame[n++]=r->kind;memset(frame+n,0,32);memcpy(frame+n,r->name,strlen(r->name));n+=32;
        frame[n++]=r->object;frame[n++]=r->section;put32(frame+n,r->offset);n+=4;
        if(r->kind==2){frame[n++]=r->reloc;put32(frame+n,r->addend);n+=4;}
    }
    frame[n++]=0xa7;
    return n;
}
#ifndef CAO_EMBED_NORMALIZER
int main(int argc,char **argv){
    if(argc<2||argc>1+MAX_OBJECTS){
        fputs("usage: elf-symbol-normalize INPUT.o [INPUT.o ...] > symbols.frame\n",stderr);return 2;
    }
    uint8_t *scratch=malloc(MAX_BYTES+1u);
    if(!scratch)return fail("<input>","out of memory");
    Table table={0};
    for(int i=1;i<argc;++i){
        FILE *f=fopen(argv[i],"rb");
        if(!f){free(scratch);return fail(argv[i],"cannot open object");}
        size_t n=fread(scratch,1,MAX_BYTES+1u,f);
        int bad=ferror(f);fclose(f);
        if(bad||n>MAX_BYTES){free(scratch);return fail(argv[i],"unreadable object or byte limit");}
        if(decode(&table,argv[i],(uint8_t)i,scratch,n)){free(scratch);return 1;}
    }
    free(scratch);
    uint8_t frame[3+MAX_RECORDS*44];
    size_t n=encode_table(&table,frame);
    return !n?fail("<input>","no symbol records"):
        fwrite(frame,1,n,stdout)!=n||fflush(stdout)?1:0;
}

#endif
