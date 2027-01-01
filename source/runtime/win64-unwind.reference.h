// SPDX-License-Identifier: MIT
/* Bounded AMD64 version-1 non-handler unwind profile. Shared by the
 * native COFF linker and the independent PE carrier writer. */
#define UW_RVA 0x2080u
static U uw16(const B*p){return p[0]|((U)p[1]<<8);}
static U uw32(const B*p){return uw16(p)|(uw16(p+2)<<16);}
static int uw_nonvolatile(U r){return r==3||r==5||r==6||r==7||r>=12;}
__attribute__((optimize("no-jump-tables"))) static U uw_record(const B*p,U n){
 if(n<4||p[0]!=1)return 0; /* version 1, no EH/UH/chain flags */
 U pro=p[1],slots=p[2],reg=p[3]&15,offset=p[3]>>4,frame=0,prev=pro+1;
 U bytes=4+2*((slots+1)&~1u);
 if(bytes>n||(!reg&&offset)||(reg&&!uw_nonvolatile(reg)))return 0;
 for(U i=0;i<slots;){
  U at=p[4+2*i],op=p[5+2*i]&15,info=p[5+2*i]>>4,extra=0;
  if(!at||at>=prev)return 0;prev=at;
  if(op==0){if(!uw_nonvolatile(info))return 0;} /* PUSH_NONVOL */
  else if(op==1){if(info>1)return 0;extra=info?2:1;} /* ALLOC_LARGE */
  else if(op==2){} /* ALLOC_SMALL */
  else if(op==3){if(info||!reg||frame++)return 0;} /* SET_FPREG */
  else if(op==4||op==5){if(!uw_nonvolatile(info))return 0;extra=op==4?1:2;}
  else if(op==8||op==9){if(info<6)return 0;extra=op==8?1:2;}
  else return 0; /* no machine frames, spare or v2 epilog opcodes */
  if(extra>=slots-i)return 0;
  if(op==1){
   U z=info?uw32(p+6+2*i):8*uw16(p+6+2*i);
   if(!z||(z&7))return 0;
  }else if(op==5||op==9){
   U z=uw32(p+6+2*i);if(z&(op==5?7:15))return 0;
  }
  i+=1+extra;
 }
 if((reg&&!frame)||(!reg&&frame))return 0;
 if((slots&1)&&uw16(p+4+2*slots))return 0;
 return bytes;
}
static int uw_xdata(const B*p,U n){
 if(!n||(n&3))return 0;
 for(U i=0;i<n;){U z=uw_record(p+i,n-i);if(!z)return 0;i+=z;}
 return 1;
}
/* Every legal record starts at a four-byte boundary. Index exactly
 * those starts once using one bit per aligned offset, not a linear
 * rescan for each .pdata entry. A reference to a slot within an
 * otherwise valid record must still be rejected. */
static B*uw_index(const B*p,U n){
 if(!n||(n&3))return 0;
 B*bits=API(0x401098,B*,void*,Q,U,U)(0,(Q)(n-1)/32+1,0x3000,4);
 if(!bits)return 0;
 for(U i=0;i<n;){
  U z=uw_record(p+i,n-i);if(!z)return 0;
  bits[i>>5]|=(B)(1u<<((i>>2)&7));i+=z;
 }
 return bits;
}
static int uw_start(const B*bits,U off){return !(off&3)&&(bits[off>>5]&(1u<<((off>>2)&7)));}
static int uw_table(const B*payload,U rx,U code,U xs,U xn,U ps){
 if(!code||code>xs||xs>rx||xn>rx-xs||ps!=xs+xn||(xs&3)||(ps&3)||
    ps>=rx||(rx-ps)%12)return 0;
 B*bits=uw_index(payload+xs,xn);if(!bits)return 0;
 U prev=UW_RVA;
 for(U at=ps;at<rx;at+=12){
  const B*r=payload+at;
  U begin=uw32(r),end=uw32(r+4),unwind=uw32(r+8);
  if(begin<prev||end<=begin||end>UW_RVA+code||unwind<UW_RVA+xs||
     unwind>=UW_RVA+ps)return 0;
  U x=unwind-UW_RVA;
  if(!uw_start(bits,x-xs)||payload[x+1]>end-begin)return 0;
  prev=end;
 }
 return 1;
}
