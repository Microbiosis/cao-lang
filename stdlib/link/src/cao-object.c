// SPDX-License-Identifier: MIT
#include "cao-object.h"
#include "cao-image.h"
#include <limits.h>
#include <stdlib.h>
#include <string.h>

enum {
    SHT_NULL=0, SHT_PROGBITS=1, SHT_SYMTAB=2, SHT_STRTAB=3, SHT_RELA=4,
    SHT_DYNAMIC=6, SHT_NOBITS=8, SHT_REL=9, SHT_DYNSYM=11,
    SHT_GROUP=17, SHT_SYMTAB_SHNDX=18, SHT_RELR=19,
    SHF_ALLOC=2, SHF_EXEC=4, SHF_MERGE=16, SHF_STRINGS=32,
    SHN_ABS=0xfff1, R_PC32=2, R_PLT32=4,
    MAX_SECTIONS=256, SECTION_BYTES=64, SYMBOL_BYTES=24, RELA_BYTES=24
};
typedef struct {
    uint64_t flags, off, len, align, entsize;
    uint32_t type, link, info;
    size_t dst;
    int mapped;
} Section;

static uint64_t u64(const uint8_t *p) {
    return cao_image_u32(p)|((uint64_t)cao_image_u32(p+4)<<32);
}
static int range(uint64_t off,uint64_t count,uint64_t n) {
    return off<=n&&count<=n-off;
}
static int overlap(uint64_t l,uint64_t ln,uint64_t r,uint64_t rn) {
    return ln&&rn&&l<r+rn&&r<l+ln;
}

static int sections(const uint8_t *p,size_t n,Section *s,unsigned count,uint64_t shoff,
                    unsigned *sym,size_t *used) {
    unsigned text=0;
    for(unsigned i=0;i<count;++i){
        const uint8_t *h=p+shoff+i*SECTION_BYTES;
        Section *a=s+i;
        *a=(Section){.type=cao_image_u32(h+4),.flags=u64(h+8),.off=u64(h+24),
            .len=u64(h+32),.link=cao_image_u32(h+40),.info=cao_image_u32(h+44),
            .align=u64(h+48),.entsize=u64(h+56)};
        if((a->align&&(a->align&(a->align-1)))||u64(h+16)||
           (a->type!=SHT_NOBITS&&!range(a->off,a->len,n)))return 1;
        if(!i&&(a->type!=SHT_NULL||a->flags||a->len))return 1;
        if(a->type!=SHT_NOBITS&&a->len){
            if(a->off<64||overlap(a->off,a->len,shoff,count*SECTION_BYTES)||
               (a->align&&a->off%a->align))return 1;
            for(unsigned j=1;j<i;++j)
                if(s[j].type!=SHT_NOBITS&&overlap(a->off,a->len,s[j].off,s[j].len))return 1;
        }
        switch(a->type){
        case SHT_SYMTAB: if(*sym)return 1;*sym=i;break;
        case SHT_REL:case SHT_GROUP:case SHT_SYMTAB_SHNDX:case SHT_RELR:
        case SHT_DYNSYM:case SHT_DYNAMIC:return 1;
        default:break;
        }
        if((a->flags&SHF_ALLOC)&&a->len){
            const uint64_t allowed=(a->flags&SHF_EXEC)?SHF_ALLOC|SHF_EXEC:SHF_ALLOC|SHF_MERGE|SHF_STRINGS;
            if(a->type!=SHT_PROGBITS||(a->flags&~allowed)||a->align>16||
               ((a->flags&SHF_STRINGS)&&!(a->flags&SHF_MERGE)))return 1;
            const size_t al=a->align?(size_t)a->align:1;
            a->dst=(*used+al-1)&~(al-1);
            if(!range(a->dst,a->len,CAO_IMAGE_SLOT-CAO_IMAGE_HEADER))return 1;
            a->mapped=1;
            *used=a->dst+(size_t)a->len;
            if(a->flags&SHF_EXEC)++text;
        }
    }
    return !text||!*sym;
}

static int symbols(const uint8_t *p,const Section *se,unsigned count,unsigned sym,
                   const char *entry,size_t *entry_at) {
    const Section *t=se+sym;
    if(!t->link||t->link>=count||t->len<2*SYMBOL_BYTES||t->len%SYMBOL_BYTES||
       t->entsize!=SYMBOL_BYTES||t->info>t->len/SYMBOL_BYTES)return 1;
    const Section *strings=se+t->link;
    if(strings->type!=SHT_STRTAB||!strings->len)return 1;
    const uint8_t *tab=p+strings->off,*syms=p+t->off;
    if(tab[0]||tab[strings->len-1]||u64(syms)||u64(syms+8)||u64(syms+16))return 1;
    unsigned found=0;
    for(uint64_t i=SYMBOL_BYTES;i<t->len;i+=SYMBOL_BYTES){
        const uint8_t *s=syms+i;
        const uint32_t no=cao_image_u32(s);
        const unsigned ndx=cao_image_u16(s+6);
        const uint64_t value=u64(s+8),len=u64(s+16);
        if(no>=strings->len||!memchr(tab+no,0,(size_t)(strings->len-no))||!ndx||
           (ndx>=count&&ndx!=SHN_ABS)||s[5]>3)return 1;
        if(ndx<count&&se[ndx].mapped&&!range(value,len,se[ndx].len))return 1;
        if(strcmp((const char *)tab+no,entry))continue;
        if(found++||ndx>=count||!se[ndx].mapped||!(se[ndx].flags&SHF_EXEC)||
           s[4]!=0x12||s[5]||!len)return 1;
        *entry_at=se[ndx].dst+(size_t)value;
    }
    return !found;
}

static int patches(const uint8_t *p,const Section *se,unsigned count,unsigned sym,
                   uint8_t *data,uint8_t *patched) {
    const Section *t=se+sym;
    const uint8_t *syms=p+t->off;
    for(unsigned i=1;i<count;++i){
        const Section *r=se+i;
        if(r->type!=SHT_RELA)continue;
        if(r->link!=sym||!r->info||r->info>=count||!se[r->info].mapped||
           r->entsize!=RELA_BYTES||r->len%RELA_BYTES)return 1;
        const Section *to=se+r->info;
        for(uint64_t k=0;k<r->len;k+=RELA_BYTES){
            const uint8_t *e=p+r->off+k;
            const uint64_t at=u64(e),raw=u64(e+16);
            const unsigned type=cao_image_u32(e+8),si=cao_image_u32(e+12);
            if((type!=R_PC32&&type!=R_PLT32)||!si||si>=t->len/SYMBOL_BYTES||
               !range(at,4,to->len))return 1;
            const uint8_t *s=syms+(uint64_t)si*SYMBOL_BYTES;
            const unsigned ndx=cao_image_u16(s+6);
            if(!ndx||ndx>=count||!se[ndx].mapped||
               (type==R_PLT32&&(!(se[ndx].flags&SHF_EXEC)||(s[4]&15u)!=2u)))return 1;

            /* Sign-extend a bounded addend without converting large uint64_t to int64_t.
             * Local PLT32 targets bind directly: the "L" target is this function,
             * not an external PLT slot. The common load address cancels from S+A-P. */
            int64_t addend;
            if(raw<=INT32_MAX)addend=(int64_t)raw;
            else if(raw>=UINT64_MAX-(uint64_t)INT32_MAX)addend=-1-(int64_t)(UINT64_MAX-raw);
            else return 1;
            const size_t place=to->dst+(size_t)at;
            const int64_t target=(int64_t)se[ndx].dst+(int64_t)u64(s+8);
            const int64_t ref=target+addend;
            /* Accept instruction-end bias (up to the x86 instruction limit)
             * and one-past addresses, but do not link references outside the
             * defining section. PLT32 must be the ordinary call/jump form. */
            if((type==R_PLT32&&addend!=-4)||ref<(int64_t)se[ndx].dst-15||
               ref>(int64_t)se[ndx].dst+(int64_t)se[ndx].len)return 1;
            const int64_t value=ref-(int64_t)place;
            if(value<INT32_MIN||value>INT32_MAX||
               patched[place]||patched[place+1]||patched[place+2]||patched[place+3])return 1;
            memset(patched+place,1,4);
            cao_image_p32(data+place,(uint32_t)value);
        }
    }
    return 0;
}

int cao_object_parse(const uint8_t *p,size_t n,const char *entry,cao_object *out) {
    if(!out)return 1;
    *out=(cao_object){0};
    if(!p||!entry||n<64||n>CAO_IMAGE_SLOT||memcmp(p,"\177ELF\2\1\1\0\0",9)||
       cao_image_u16(p+16)!=1||cao_image_u16(p+18)!=62||cao_image_u32(p+20)!=1||
       u64(p+24)||u64(p+32)||cao_image_u32(p+48)||cao_image_u16(p+52)!=64||
       cao_image_u16(p+56)||cao_image_u16(p+58)!=SECTION_BYTES)return 1;
    const unsigned count=cao_image_u16(p+60),shstr=cao_image_u16(p+62);
    const uint64_t shoff=u64(p+40);
    if(count<4||count>MAX_SECTIONS||!shstr||shstr>=count||
       shoff<64||!range(shoff,count*SECTION_BYTES,n))return 1;
    Section s[MAX_SECTIONS];unsigned sym=0;size_t used=0,entry_at=0;
    if(sections(p,n,s,count,shoff,&sym,&used)||s[shstr].type!=SHT_STRTAB||
       symbols(p,s,count,sym,entry,&entry_at))return 1;
    uint8_t *data=calloc(used,1),*marks=calloc(used,1);
    if(!data||!marks){free(data);free(marks);return 1;}
    for(unsigned i=1;i<count;++i)
        if(s[i].mapped)memcpy(data+s[i].dst,p+s[i].off,(size_t)s[i].len);
    int bad=patches(p,s,count,sym,data,marks);
    free(marks);
    if(bad){free(data);return 1;}
    *out=(cao_object){.text=data,.size=used,.entry=entry_at};
    return 0;
}
void cao_object_free(cao_object *o){
    if(o){free(o->text);*o=(cao_object){0};}
}
