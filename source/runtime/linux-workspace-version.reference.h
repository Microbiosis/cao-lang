// SPDX-License-Identifier: MIT
#ifndef CAO_WORKSPACE_VERSION_REFERENCE_H
#define CAO_WORKSPACE_VERSION_REFERENCE_H
struct parsed_version {
    unsigned long core[3];
    int pre, build;
};
static int digit(char c){return c>='0'&&c<='9';}
static int tagchar(char c){
    return digit(c)||(c>='A'&&c<='Z')||(c>='a'&&c<='z')||c=='-';
}
static int tag(const char **position,int pre){
    const char *s=*position;
    for(;;){
        const char *start=s;
        int numeric=1;
        while(tagchar(*s)){numeric&=digit(*s);s++;}
        if(s==start||(pre&&numeric&&s-start>1&&*start=='0'))return 0;
        if(*s!='.')break;
        s++;
    }
    *position=s;return 1;
}
static int parse_version(const char *s,struct parsed_version *v) {
    for(int i=0;i<3;i++){
        unsigned long n=0;
        if(!digit(*s)||(*s=='0'&&digit(s[1])))return 0;
        do {
            unsigned d=*s++-'0';
            if(n>(~0UL-d)/10)return 0;
            n=10*n+d;
        }while(digit(*s));
        v->core[i]=n;
        if(i<2&&*s++!='.')return 0;
    }
    v->pre=*s=='-';
    if(v->pre){s++;if(!tag(&s,1))return 0;}
    v->build=*s=='+';
    if(v->build){s++;if(!tag(&s,0))return 0;}
    return !*s;
}
#endif
