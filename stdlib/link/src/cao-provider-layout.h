// SPDX-License-Identifier: MIT
#ifndef CAO_PROVIDER_LAYOUT_H
#define CAO_PROVIDER_LAYOUT_H
#include "cao-image.h"
#include "cao-object.h"

typedef struct { uint32_t size, at; uint16_t align; } cao_layout_part;

/* section-layout starts at 4096; provider images use slot-local offsets.
 * The origin is a multiple of every supported alignment. */
static int cao_provider_layout(cao_layout_part *parts, unsigned count, uint32_t limit,
                               cao_object_frame_runner run, const void *ctx, size_t *used) {
    enum { BASE=4096, MAX=CAO_PROVIDER_SECTION_LIMIT };
    uint8_t frame[4+6*MAX], result[5+4*MAX];
    if(!run||!count||count>MAX)return 1;
    cao_image_p16(frame,(uint16_t)count);frame[2]=0xa6;
    for(unsigned i=0;i<count;++i){
        const unsigned align=parts[i].align;
        if(!parts[i].size||!align||align>16||(align&(align-1)))return 1;
        cao_image_p16(frame+3+6*i,(uint16_t)align);
        cao_image_p32(frame+5+6*i,parts[i].size);
    }
    frame[3+6*count]=0xa7;
    if(run(ctx,frame,4+6*count,result,5+4*count)||result[4+4*count]!=0xa8)return 1;
    uint32_t end=0;
    for(unsigned i=0;i<count;++i){
        uint32_t pos=cao_image_u32(result+4*i);
        if(pos<BASE)return 1;
        pos-=BASE;
        cao_layout_part *p=parts+i;
        if(pos<end||pos-end>=p->align||pos%p->align||pos>limit||p->size>limit-pos)return 1;
        p->at=pos;end=pos+p->size;
    }
    if(cao_image_u32(result+4*count)!=BASE+end)return 1;
    *used=end;
    return 0;
}
#endif
