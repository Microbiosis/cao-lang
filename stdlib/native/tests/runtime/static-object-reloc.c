// SPDX-License-Identifier: MIT
/* Host-side parser stress test for the real, freestanding Ember ELF fixture. */
#include "cao-object.h"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint32_t state=UINT32_C(0xb4b846b1);
static unsigned random32(void) {
    state^=state<<13;state^=state>>17;state^=state<<5;return state;
}
int main(int argc,char **argv) {
    const char *path=argc==2?argv[1]:"examples/native/provider/ember.o";
    FILE *f=fopen(path,"rb");assert(f);
    assert(!fseek(f,0,SEEK_END));
    long n=ftell(f);assert(n>=64&&n<=65536);assert(!fseek(f,0,SEEK_SET));
    size_t len=(size_t)n;
    uint8_t *base=malloc(len),*scratch=malloc(len);
    assert(base&&scratch&&fread(base,1,len,f)==len&&!fclose(f));
    cao_object valid;
    assert(!cao_object_parse(base,len,"cao_ember_provider",&valid));
    assert(valid.text&&valid.size&&valid.entry<valid.size);
    cao_object_free(&valid);
    assert(!valid.text&&!valid.size&&!valid.entry);

    unsigned pass=0,reject=0;
    for(unsigned i=0;i<20000u;++i){
        memcpy(scratch,base,len);
        unsigned changes=1u+random32()%12u;
        for(unsigned k=0;k<changes;++k){
            unsigned at=random32()%(unsigned)len;
            scratch[at]^=(uint8_t)random32();
        }
        size_t sample=(i%4u)?len:(size_t)(random32()%(unsigned)len);
        cao_object v;
        if(cao_object_parse(scratch,sample,"cao_ember_provider",&v)){
            assert(!v.text&&!v.size&&!v.entry);++reject;
        }else{
            assert(v.text&&v.entry<v.size&&v.size<=1048576u);++pass;
        }
        cao_object_free(&v);
    }
    assert(pass&&reject);
    printf("20000 parser cases (%u accepted, %u rejected); never executed mutated inputs\n",pass,reject);
    free(base);free(scratch);return 0;
}
