// SPDX-License-Identifier: MIT
#include "cao-object.h"
#include "cao-image.h"
#include "cao-provider-layout.h"
#include <limits.h>
#include <stdlib.h>
#include <string.h>

enum {
    SHT_NULL=0, SHT_PROGBITS=1, SHT_SYMTAB=2, SHT_STRTAB=3, SHT_RELA=4,
    SHT_DYNAMIC=6, SHT_NOBITS=8, SHT_REL=9, SHT_DYNSYM=11,
    SHT_GROUP=17, SHT_SYMTAB_SHNDX=18, SHT_RELR=19,
    SHF_ALLOC=2, SHF_EXEC=4, SHF_MERGE=16, SHF_STRINGS=32,
    SHN_ABS=0xfff1, R_PC32=2, R_PLT32=4,
    MAX_SECTIONS=CAO_PROVIDER_SECTION_LIMIT, SECTION_BYTES=CAO_PROVIDER_SECTION_BYTES, SYMBOL_BYTES=CAO_PROVIDER_SYMBOL_BYTES, RELA_BYTES=CAO_PROVIDER_RELA_BYTES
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

static int native_section_map(const uint8_t *p,size_t n,unsigned count,
                              size_t *used,uint8_t *out,
                              cao_object_frame_runner run,const void *tool) {
    uint8_t *wire=calloc(n+21u,1);
    if(!wire)return 1;
    memcpy(wire,"CSM1",4);
    cao_image_p32(wire+4,(uint32_t)n);
    cao_image_p32(wire+8,count);
    memcpy(wire+20,p,n);
    wire[n+20u]=0xa7;
    int bad=run(tool,wire,n+21u,out,5u+4u*count);
    free(wire);
    if(bad||out[4u+4u*count]!=0xa8)return 1;
    *used=cao_image_u32(out);
    return !*used||*used>CAO_IMAGE_SLOT-CAO_IMAGE_HEADER;
}

static int sections(const uint8_t *p,size_t n,Section *s,unsigned count,uint64_t shoff,
                    const uint8_t *records,unsigned *sym,size_t *used,
                    cao_object_frame_runner run,const void *layout_tool) {
    cao_layout_part parts[MAX_SECTIONS];
    const size_t limit=CAO_IMAGE_SLOT-CAO_IMAGE_HEADER;
    unsigned text=0,mapped=0;
    for(unsigned i=0;i<count;++i){
        Section *a=s+i;
        if(records){
            const uint8_t *r=records+i*CAO_PROVIDER_SECTION_RECORD;
            *a=(Section){.type=cao_image_u32(r),.flags=u64(r+4),.off=u64(r+12),
                .len=u64(r+20),.link=cao_image_u32(r+28),.info=cao_image_u32(r+32),
                .align=u64(r+36),.entsize=u64(r+44)};
        }else{
            const uint8_t *h=p+shoff+i*SECTION_BYTES;
            *a=(Section){.type=cao_image_u32(h+4),.flags=u64(h+8),.off=u64(h+24),
                .len=u64(h+32),.link=cao_image_u32(h+40),.info=cao_image_u32(h+44),
                .align=u64(h+48),.entsize=u64(h+56)};
            if(u64(h+16))return 1;
        }
        /* Keep bounds and layout checks independent of staged decoding. */
        if((a->align&&(a->align&(a->align-1)))||
           (a->type!=SHT_NOBITS&&!range(a->off,a->len,n)))return 1;
        if(!i&&(a->type!=SHT_NULL||a->flags||a->len))return 1;
        if(a->type!=SHT_NOBITS&&a->len){
            if(a->off<64||overlap(a->off,a->len,shoff,count*SECTION_BYTES)||
               (a->align&&a->off%a->align))return 1;
            for(unsigned j=1;j<i;++j)
                if(s[j].type!=SHT_NOBITS&&overlap(a->off,a->len,s[j].off,s[j].len))return 1;
        }
        switch(a->type){
        case SHT_SYMTAB: if(sym){if(*sym)return 1;*sym=i;}break;
        case SHT_REL:case SHT_GROUP:case SHT_SYMTAB_SHNDX:case SHT_RELR:
        case SHT_DYNSYM:case SHT_DYNAMIC:return 1;
        default:break;
        }
        if((a->flags&SHF_ALLOC)&&a->len){
            const uint64_t allowed=(a->flags&SHF_EXEC)?SHF_ALLOC|SHF_EXEC:SHF_ALLOC|SHF_MERGE|SHF_STRINGS;
            if(a->type!=SHT_PROGBITS||(a->flags&~allowed)||a->align>16||
               ((a->flags&SHF_STRINGS)&&!(a->flags&SHF_MERGE)))return 1;
            const size_t al=a->align?(size_t)a->align:1;
            a->mapped=1;
            if(records){
                if(a->len>limit)return 1;
                parts[mapped++]=(cao_layout_part){.size=(uint32_t)a->len,.align=(uint16_t)al};
            }else{
                a->dst=(*used+al-1)&~(al-1);
                if(!range(a->dst,a->len,limit))return 1;
                *used=a->dst+(size_t)a->len;
            }
            if(a->flags&SHF_EXEC)++text;
        }
    }
    if(!text||(sym&&!*sym))return 1;
    if(records){
        if(cao_provider_layout(parts,mapped,(uint32_t)limit,run,layout_tool,used))return 1;
        for(unsigned i=0,j=0;i<count;++i)if(s[i].mapped)s[i].dst=parts[j++].at;
    }
    return 0;
}

typedef struct {
    uint64_t value, len;
    uint32_t name;
    unsigned ndx, info, visibility;
} Symbol;

static Symbol symbol_at(const uint8_t *p,const uint8_t *records,size_t i) {
    if(records){
        const uint8_t *r=records+i*CAO_PROVIDER_SYMBOL_RECORD;
        return (Symbol){.value=u64(r+7),.len=u64(r+15),
            .name=(uint32_t)r[4]|((uint32_t)r[5]<<8)|((uint32_t)r[6]<<16),
            .ndx=cao_image_u16(r),.info=r[2],.visibility=r[3]};
    }
    const uint8_t *s=p+i*SYMBOL_BYTES;
    return (Symbol){.value=u64(s+8),.len=u64(s+16),.name=cao_image_u32(s),
        .ndx=cao_image_u16(s+6),.info=s[4],.visibility=s[5]};
}

static int symbols(const uint8_t *p,size_t n,const Section *se,unsigned count,unsigned *index,
                   const uint8_t *records,size_t record_size,const uint8_t *native_map,const char *entry,size_t *entry_at,
                   cao_object_frame_runner run,const void *entry_tool,size_t image_size) {
    if(entry_tool){
        const size_t name_len=strlen(entry);
        if(!records||!record_size||!name_len||name_len>1024u)return 1;
        const size_t wire_len=20u+n+name_len+count*(native_map?4u:12u)+record_size;
        uint8_t *wire=malloc(wire_len);
        if(!wire)return 1;
        memcpy(wire,native_map?"CSE4":"CSE3",4);
        cao_image_p32(wire+4,(uint32_t)n);
        cao_image_p32(wire+8,0);
        cao_image_p32(wire+12,count);
        cao_image_p32(wire+16,(uint32_t)name_len);
        memcpy(wire+20,p,n);
        memcpy(wire+20+n,entry,name_len);
        uint8_t *row=wire+20+n+name_len;
        if(native_map){
            memcpy(row,native_map+4u,4u*count);
            row+=4u*count;
        }else for(unsigned i=0;i<count;++i,row+=12){
            cao_image_p32(row,se[i].mapped?(uint32_t)se[i].len:0);
            cao_image_p32(row+4,se[i].mapped?(uint32_t)se[i].dst:0);
            cao_image_p32(row+8,se[i].mapped?((se[i].flags&SHF_EXEC)?2u:1u):0);
        }
        memcpy(row,records,record_size-1u);
        wire[wire_len-1u]=0xa7;
        uint8_t result[9];
        const int bad=run(entry_tool,wire,wire_len,result,sizeof result);
        free(wire);
        if(bad||result[8]!=0xa8)return 1;
        *index=cao_image_u32(result+4);
        if(!*index||*index>=count)return 1;
        *entry_at=cao_image_u32(result);
        return *entry_at>=image_size;
    }
    const Section *t=se+*index;
    if(!t->link||t->link>=count||t->len<2*SYMBOL_BYTES||t->len%SYMBOL_BYTES||
       t->entsize!=SYMBOL_BYTES||t->info>t->len/SYMBOL_BYTES)return 1;
    const Section *strings=se+t->link;
    if(strings->type!=SHT_STRTAB||!strings->len)return 1;
    const size_t symbol_count=(size_t)(t->len/SYMBOL_BYTES);
    if(symbol_count>CAO_PROVIDER_SYMBOL_LIMIT)return 1;
    if(records){
        if(record_size!=symbol_count*CAO_PROVIDER_SYMBOL_RECORD+1u||records[record_size-1u]!=0xa8)return 1;
    }else if(record_size)return 1;
    const uint8_t *tab=p+strings->off,*syms=p+t->off;
    Symbol zero=symbol_at(syms,records,0);
    if(tab[0]||tab[strings->len-1]||zero.value||zero.len||zero.name||
       zero.ndx||zero.info||zero.visibility)return 1;
    unsigned found=0;
    for(size_t i=1;i<symbol_count;++i){
        Symbol s=symbol_at(syms,records,i);
        const uint32_t no=s.name;
        const unsigned ndx=s.ndx;
        const uint64_t value=s.value,len=s.len;
        if(no>=strings->len||!memchr(tab+no,0,(size_t)(strings->len-no))||!ndx||
           (ndx>=count&&ndx!=SHN_ABS)||s.visibility>3)return 1;
        if(ndx<count&&se[ndx].mapped&&!range(value,len,se[ndx].len))return 1;
        if(strcmp((const char *)tab+no,entry))continue;
        if(found++||ndx>=count||!se[ndx].mapped||!(se[ndx].flags&SHF_EXEC)||
           s.info!=0x12||s.visibility||!len)return 1;
        *entry_at=se[ndx].dst+(size_t)value;
    }
    return !found;
}

enum { PATCH_BATCH_LIMIT=255, PATCH_FRAME_ROW=12, PATCH_BYTES=4 };
typedef struct {
    uint8_t frame[3+PATCH_BATCH_LIMIT*PATCH_FRAME_ROW];
    size_t locations[PATCH_BATCH_LIMIT];
    unsigned count;
} PatchBatch;

/* Transport the normalized ELF metadata without selecting symbols or
 * calculating relocation words in the C bridge. */
static int native_reloc_plan(const uint8_t *p,size_t n,const uint8_t *native_map,unsigned count,unsigned sym,size_t used,
        const uint8_t *symbols,size_t symbol_size,const uint8_t *relocs,size_t reloc_size,
        cao_object_frame_runner run,const void *tool,uint8_t *output,size_t nr){
    const size_t ns=(symbol_size-1u)/CAO_PROVIDER_SYMBOL_RECORD;
    if(relocs[reloc_size-1u]!=0xa8)return 1;
    const size_t len=29u+n+count*4u+ns*CAO_PROVIDER_SYMBOL_RECORD;
    uint8_t *frame=malloc(len);
    if(!frame)return 1;
    memcpy(frame,"CRP3",4);
    cao_image_p32(frame+4,count);
    cao_image_p32(frame+8,(uint32_t)ns);
    cao_image_p32(frame+12,(uint32_t)nr);
    cao_image_p32(frame+16,(uint32_t)used);
    cao_image_p32(frame+20,(uint32_t)n);
    cao_image_p32(frame+24,sym);
    memcpy(frame+28,p,n);
    memcpy(frame+28+n,native_map+4u,4u*count);
    uint8_t *row=frame+28+n+4u*count;
    memcpy(row,symbols,symbol_size-1u);
    row+=symbol_size-1u;
    *row=0xa7;
    const int bad=run(tool,frame,len,output,8u*nr+1u)||output[8u*nr]!=0xa8;
    free(frame);
    return bad;
}

static int patch_flush(PatchBatch *batch,cao_object_frame_runner calc,const void *context,
                       uint8_t *data) {
    if(!batch->count)return 0;
    uint8_t bytes[1+PATCH_BATCH_LIMIT*PATCH_BYTES];
    const size_t end=2u+batch->count*PATCH_FRAME_ROW;
    const size_t body=batch->count*PATCH_BYTES;
    batch->frame[0]=(uint8_t)batch->count;
    batch->frame[1]=0xa6;
    batch->frame[end]=0xa7;
    if(calc(context,batch->frame,end+1u,bytes,body+1u)||bytes[body]!=0xa8)return 1;
    for(unsigned i=0;i<batch->count;++i)
        memcpy(data+batch->locations[i],bytes+i*PATCH_BYTES,PATCH_BYTES);
    batch->count=0;
    return 0;
}

static int patches(const uint8_t *p,const Section *se,unsigned count,unsigned sym,
                   const uint8_t *records,const uint8_t *relocs,size_t rel_size,
                   cao_object_frame_runner calc,const void *context,
                   uint8_t *data,uint8_t *patched) {
    PatchBatch batch={0};
    if(relocs){
        if(!rel_size||(rel_size-1u)%CAO_PROVIDER_RELA_RECORD||relocs[rel_size-1u]!=0xa8)return 1;
    }else if(rel_size)return 1;
    size_t left=relocs?(rel_size-1u)/CAO_PROVIDER_RELA_RECORD:0;
    const Section *t=se+sym;
    const uint8_t *syms=p+t->off;
    for(unsigned i=1;i<count;++i){
        const Section *r=se+i;
        if(r->type!=SHT_RELA)continue;
        if(r->link!=sym||!r->info||r->info>=count||!se[r->info].mapped||
           r->entsize!=RELA_BYTES||r->len%RELA_BYTES)return 1;
        const Section *to=se+r->info;
        for(uint64_t k=0;k<r->len;k+=RELA_BYTES){
            uint64_t at,raw;
            unsigned type,si;
            if(relocs){
                if(!left)return 1;
                --left;
                at=(uint32_t)relocs[0]|((uint32_t)relocs[1]<<8)|((uint32_t)relocs[2]<<16);
                type=relocs[3];
                si=cao_image_u16(relocs+4);
                const uint32_t lo=cao_image_u32(relocs+6);
                raw=(uint64_t)lo|(lo>INT32_MAX?(UINT64_MAX<<32):0);
                relocs+=CAO_PROVIDER_RELA_RECORD;
            }else{
                const uint8_t *e=p+r->off+k;
                at=u64(e);raw=u64(e+16);
                type=cao_image_u32(e+8);si=cao_image_u32(e+12);
            }
            if((type!=R_PC32&&type!=R_PLT32)||!si||si>=t->len/SYMBOL_BYTES||
               !range(at,4,to->len))return 1;
            Symbol s=symbol_at(syms,records,si);
            const unsigned ndx=s.ndx;
            if(!ndx||ndx>=count||!se[ndx].mapped||
               (type==R_PLT32&&(!(se[ndx].flags&SHF_EXEC)||(s.info&15u)!=2u)))return 1;

            /* Sign-extend a bounded addend without converting large uint64_t to int64_t.
             * Local PLT32 targets bind directly: the "L" target is this function,
             * not an external PLT slot. The common load address cancels from S+A-P. */
            int64_t addend;
            if(raw<=INT32_MAX)addend=(int64_t)raw;
            else if(raw>=UINT64_MAX-(uint64_t)INT32_MAX)addend=-1-(int64_t)(UINT64_MAX-raw);
            else return 1;
            const size_t place=to->dst+(size_t)at;
            const int64_t target=(int64_t)se[ndx].dst+(int64_t)s.value;
            const int64_t ref=target+addend;
            /* Accept instruction-end bias (up to the x86 instruction limit)
             * and one-past addresses, but do not link references outside the
             * defining section. PLT32 must be the ordinary call/jump form. */
            if((type==R_PLT32&&addend!=-4)||ref<(int64_t)se[ndx].dst-15||
               ref>(int64_t)se[ndx].dst+(int64_t)se[ndx].len)return 1;
            if(patched[place]||patched[place+1]||patched[place+2]||patched[place+3])return 1;
            memset(patched+place,1,PATCH_BYTES);
            if(calc){
                // Here ref is known to be within the mapped image +/- its
                // allowed small instruction-end bias. rel32 uses S, P, A.
                uint8_t *row=batch.frame+2u+batch.count*PATCH_FRAME_ROW;
                cao_image_p32(row,(uint32_t)target);
                cao_image_p32(row+4,(uint32_t)place);
                cao_image_p32(row+8,(uint32_t)addend);
                batch.locations[batch.count++]=place;
                if(batch.count==PATCH_BATCH_LIMIT&&patch_flush(&batch,calc,context,data))return 1;
            }else{
                const int64_t value=ref-(int64_t)place;
                if(value<INT32_MIN||value>INT32_MAX)return 1;
                cao_image_p32(data+place,(uint32_t)value);
            }
        }
    }
    return left!=0||(calc&&patch_flush(&batch,calc,context,data));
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
    return cao_object_parse_sections(p,n,entry,shoff,count,shstr,NULL,0,NULL,0,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,out);
}

int cao_object_parse_sections(const uint8_t *p,size_t n,const char *entry,uint64_t shoff,
                              unsigned count,unsigned shstr,const uint8_t *records,
                              size_t record_size,const uint8_t *symbol_records,
                              size_t symbol_size,const uint8_t *reloc_records,size_t reloc_size,
                              cao_object_frame_runner calc,const void *context,
                              const void *layout_tool,const void *compose_tool,const void *entry_tool,const void *reloc_tool,cao_object *out) {
    if(!out)return 1;
    *out=(cao_object){0};
    if(!p||!entry||n<64||n>CAO_IMAGE_SLOT||count<4||count>MAX_SECTIONS||!shstr||shstr>=count||
       shoff<64||!range(shoff,count*SECTION_BYTES,n))return 1;
    if((records==NULL)!=(symbol_records==NULL)||(records==NULL)!=(reloc_records==NULL)||
       (records==NULL)!=(calc==NULL)||(records==NULL)!=(layout_tool==NULL)||((compose_tool||entry_tool||reloc_tool)&&!records)||
       ((compose_tool==NULL)!=(reloc_tool==NULL))||(compose_tool&&!entry_tool))return 1;
    if(records){
        if(record_size!=count*CAO_PROVIDER_SECTION_RECORD+1u||records[record_size-1u]!=0xa8)return 1;
    }else if(record_size)return 1;
    Section s[MAX_SECTIONS];unsigned sym=0;size_t used=0,entry_at=0;
    uint8_t native_map[5u+4u*MAX_SECTIONS];
    if(compose_tool){
        if(native_section_map(p,n,count,&used,native_map,calc,entry_tool))return 1;
    }else if(sections(p,n,s,count,shoff,records,entry_tool?NULL:&sym,&used,calc,layout_tool)||
             s[shstr].type!=SHT_STRTAB)return 1;
    if(symbols(p,n,s,count,&sym,symbol_records,symbol_size,compose_tool?native_map:NULL,
               entry,&entry_at,calc,entry_tool,used))return 1;
    uint8_t *data=calloc(used+(compose_tool!=NULL),1),*marks=compose_tool?NULL:calloc(used,1),*wire=NULL;
    int bad=1;
    if(!data||(!compose_tool&&!marks))goto finish;
    if(compose_tool){
        if(!reloc_size||(reloc_size-1u)%CAO_PROVIDER_RELA_RECORD)goto finish;
        const size_t nr=(reloc_size-1u)/CAO_PROVIDER_RELA_RECORD;
        if(nr>CAO_PROVIDER_RELA_LIMIT)goto finish;
        wire=calloc(21u+n+4u*count+8u*nr,1);
        if(!wire)goto finish;
        memcpy(wire,"CPO3",4);
        cao_image_p32(wire+4,(uint32_t)n);
        memcpy(wire+8,native_map,4u);
        memcpy(wire+20,p,n);
        memcpy(wire+20+n,native_map+4u,4u*count);
        uint8_t *at=wire+20+n+4u*count;
        cao_image_p16(wire+12,(uint16_t)count);
        cao_image_p32(wire+16,(uint32_t)nr);
        if(native_reloc_plan(p,n,native_map,count,sym,used,symbol_records,symbol_size,reloc_records,
                             reloc_size,calc,reloc_tool,at,nr))goto finish;
        uint8_t *end=at+8u*nr;
        *end=0xa7;
        bad=calc(compose_tool,wire,(size_t)(end-wire)+1u,data,used+1u)||data[used]!=0xa8;
    }else{
        for(unsigned i=1;i<count;++i)
            if(s[i].mapped)memcpy(data+s[i].dst,p+s[i].off,(size_t)s[i].len);
        bad=patches(p,s,count,sym,symbol_records,reloc_records,reloc_size,calc,context,data,marks);
    }
finish:
    free(wire);
    free(marks);
    if(bad){free(data);return 1;}
    *out=(cao_object){.text=data,.size=used,.entry=entry_at};
    return 0;
}
void cao_object_free(cao_object *o){
    if(o){free(o->text);*o=(cao_object){0};}
}
