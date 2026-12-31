// SPDX-License-Identifier: MIT
/* CSP1 fragment names: at least three digits, full decimal above 999.
   All ordinary producers/consumers/transaction cleanup and ARM/RV object
   plan consumers use this spelling. Other object ABI quotas are independent. */
enum { CSP_NAME_BYTES = 27 };
static void csp_name(char out[CSP_NAME_BYTES],unsigned long index,int slash){
    char digits[20];unsigned n=0,k=0;
    do {digits[n++]='0'+index%10;index/=10;} while(index);
    while(n<3)digits[n++]='0';
    if(slash)out[k++]='/';
    while(n)out[k++]=digits[--n];
    for(unsigned i=0;i<5;i++)out[k+i]=".cao"[i];
}
static int csp_count(unsigned long size,unsigned long *count){
    if(size<70||(size-5)%65)return 0;
    *count=(size-5)/65;return 1;
}
