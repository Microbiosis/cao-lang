// SPDX-License-Identifier: MIT
/* Validate metadata against the literal sequences, including future edits. */
#include "../../../link/src/cao-source.c"

int main(void) {
    unsigned defined=0,calls=0;
    for(unsigned i=0;i<sizeof opcodes/sizeof *opcodes;++i){
        const Opcode *v=opcodes+i;
        if(!v->pair)continue;
        ++defined;
        if(find_opcode(v->pair>>16,v->pair&0xffffu)!=i)return 1;
        if(!v->lower){++calls;continue;}
        int depth=0,low=0,high=0;
        for(const char *s=v->lower;*s;++s){
            depth+=*s=='[';depth-=*s==']';
            if(depth<low)low=depth;
            if(depth>high)high=depth;
        }
        if((low<0&&strcmp(v->lower,"]"))||depth!=v->delta||
           (unsigned)high!=v->peak||strlen(v->lower)!=v->length)return 1;
    }
    if(defined!=37||calls!=1)return 1; /* also detect overwritten table entries */
    puts("All Cao16 lowering effects agree with the primitive definitions.");
    return 0;
}
