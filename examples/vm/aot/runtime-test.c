/* Optional generic host regression, not used by cao-vm at runtime.
 * SPDX-License-Identifier: MIT
 */
#include <stdio.h>
#define main cao_program_entry_for_test
#include "native.c"
#undef main
static void check(int ok,const char *message){
 if(!ok){fprintf(stderr,"FAIL: %s\n",message);exit(10);}
}
static uint32_t state=17;
static uint32_t rng(void){
 state^=state<<13;state^=state>>17;state^=state<<5;return state;
}
int main(void){
 new_arena(2048);
 put(0,123);put(1<<22,41);put(-(1<<23),211);
 check(get(0)==123&&get(1<<22)==41&&get(-(1<<23))==211,"grow preserves left/right/origin bytes");
 check(get((1<<22)+1)==0&&get(-(1<<23)-1)==0,"new cells are zero");
 int64_t base=-170003;int span=8193;
 for(int i=0;i<span;++i)put(base+16*i,1);
 check(seek(base,16)==base+16*span,"multi-level scan right");
 check(seek(base+16*(span-1),-16)==base-16,"multi-level scan left");
 put(base+16*4097,0);
 check(seek(base,16)==base+16*4097,"first gap, not last bit");
 put(base+16*4097,1);
 const int64_t d=base+7;uint8_t total=9;put(d+16*span,9);
 for(int i=0;i<span;i+=113){uint8_t v=(uint8_t)rng();total+=v;put(d+16*i,v);}
 check(transfer(base,16,7)==base+16*span&&get(d+16*span)==total,"moving transfer right");
 for(int i=0;i<span;++i)check(get(d+16*i)==0,"all source cells cleared");
 total=13;put(d-16,13);
 for(int i=0;i<span;i+=131){uint8_t v=(uint8_t)rng();total+=v;put(d+16*i,v);}
 check(transfer(base+16*(span-1),-16,7)==base-16&&get(d-16)==total,"moving transfer left");
 for(int i=0;i<span;++i)check(get(d+16*i)==0,"all reverse source cells cleared");
 for(int i=0;i<10000;++i){
  int64_t p=base+((int)(rng()%(span+3))-1)*16;put(p,(uint8_t)(rng()&1));
  int step=(rng()&1)?16:-16;int64_t q=p;while(get(q))q+=step;
  check(seek(p,step)==q,"seeded bit index differential");
 }
 puts("PASS dynamic growth, both scan directions, transfers, and 10000 scalar parity checks");
 return 0;
}
