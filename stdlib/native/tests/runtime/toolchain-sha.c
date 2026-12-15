// SPDX-License-Identifier: MIT
// Compile with stdlib/link/src/cao-sha.c; no external crypto library.
#include "../../../link/src/cao-sha.h"
#include <stdio.h>
#include <string.h>

static int vector(const char *input,size_t n,const char *expected) {
    for(size_t chunk=1;chunk<=n+1;++chunk){
        CaoSha256 s;
        char out[65];
        cao_sha256_init(&s);
        cao_sha256_update(&s,NULL,0);
        for(size_t at=0;at<n;){
            size_t size=n-at<chunk?n-at:chunk;
            cao_sha256_update(&s,input+at,size);
            at+=size;
        }
        cao_sha256_hex(&s,out);
        if(strcmp(out,expected))return 1;
    }
    return 0;
}
int main(void) {
    static const char *const inputs[]={"", "abc",
        "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
        "abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmno"
        "ijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu"};
    static const char *const hashes[]={
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
        "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1"
    };
    for(unsigned i=0;i<sizeof inputs/sizeof *inputs;++i)
        if(vector(inputs[i],strlen(inputs[i]),hashes[i])){
            fprintf(stderr,"SHA-256 vector %u failed\n",i);
            return 1;
        }
    puts("SHA-256 known-answer vectors: OK");
    return 0;
}
