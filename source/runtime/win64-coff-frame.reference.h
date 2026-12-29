#ifndef CAO_WIN64_COFF_FRAME_H
#define CAO_WIN64_COFF_FRAME_H
/* SPDX-License-Identifier: MIT
 * Short-lived exact snapshot allocation. No fixed byte quota: limit is the
 * protocol's representable unsigned length (or actual independent metadata /
 * object limit). Each geometric allocation survives until process exit;
 * allocation failure is a clean refusal and earlier buffers are bounded by
 * the growth series. Tail room is for the bounded in-place COFF packing. */
#define FRAME_MAX (~0u)
#define FRAME_OBJECT_MAX FRAME_MAX /* object packet length is representable u32 */
#define FRAME_MS __attribute__((ms_abi))
#define FRAME_API(addr,ret,...) (*(ret (FRAME_MS **)(__VA_ARGS__))(addr))
static B *frame_alloc(U n){
 return FRAME_API(0x401098,B*,void*,Q,U,U)(0,(Q)n+4096,0x3000,4);
}
static void frame_copy(B *d,const B *s,U n){for(U i=0;i<n;i++)d[i]=s[i];}
static B *frame_read(Q fd,U limit,U *length){
 U cap=limit<65536?limit:65536,at=0;*length=0;
 if(!cap)return 0;
 B *p=frame_alloc(cap);if(!p)return 0;
 for(;;){
  if(at==cap){
   B extra;U got=0;
   if(!FRAME_API(0x401088,int,Q,void*,U,U*,void*)(fd,&extra,1,&got,0)||got>1)return 0;
   if(!got)break;
   if(cap==limit)return 0;
   U next=cap>limit-cap?limit:cap*2;
   B *q=frame_alloc(next);if(!q)return 0;
   frame_copy(q,p,at);q[at++]=extra;p=q;cap=next;
  }
  if(at<cap){
   U r=0,want=cap-at;if(want>65536)want=65536;
   if(!FRAME_API(0x401088,int,Q,void*,U,U*,void*)(fd,p+at,want,&r,0)||r>want)return 0;
   if(!r)break;at+=r;
  }
 }
 *length=at;return at?p:0;
}
#ifndef CAO_WIN_FRAME_NO_ENTRY
B *frame_read_stdin(Q fd,U *length){return frame_read(fd,FRAME_MAX,length);}
#endif
#endif
