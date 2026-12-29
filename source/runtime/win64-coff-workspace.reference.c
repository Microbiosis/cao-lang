// SPDX-License-Identifier: MIT
/* Optional development reference; distribution is reconstructed from Cao.
 * Native, in-process author/verify/link for the bounded scalar-pair ABI.
 * No external manager, parser subprocess, compiler, or linker at runtime. */
#include "win64-coff-lock-author.reference.c"
typedef unsigned short W;
#define MS __attribute__((ms_abi))
#define API(addr,ret,...) (*(ret (MS **)(__VA_ARGS__))(addr))
typedef struct {const W *lock,*app;const B *frame;U n;B *input;
#ifdef CAO_WIN_UNIFIED
 const W *deps;const B *depsbytes;U depsn;
#endif
} Work;
#ifdef CAO_WIN_UNIFIED
extern int resolver_prepare(const W*,const W*,const W*,const B**,U*,const B**,U*,const B**,U*);
#endif
static int word(const W *a,const char *b){while(*b&&*a==(B)*b){a++;b++;}return !*a&&!*b;}
static B *read_file(const W *path,U limit,U *n){
 *n=0;Q h=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(path,0x80000000u,1,0,3,0x80,0);
 if(h==~0ull)return 0;
 B *p=frame_read(h,limit,n);
 return API(0x4010c0,int,Q)(h)?p:0;
}
static int write_frame(Work *w,const B *source,U s,const B *abi,U a,const B *object,U o){
 Q total=12ull+s+a+o;if(!s||!a||!o||a>4096||o>FRAME_OBJECT_MAX||total>FRAME_MAX)return 0;
 B *raw=frame_alloc((U)total);if(!raw)return 0;
 put(raw,0x31415743);put(raw+4,s);put(raw+8,a);
 B *next=copy_bytes(raw+12,source,s);next=copy_bytes(next,abi,a);copy_bytes(next,object,o);
 w->frame=make_cwb3(raw,(U)total,&w->n);return w->frame!=0;
}
static int approved_frame(const Work *w,const W *path){
 U n;B *approved=read_file(path,FRAME_MAX,&n);
 if(!approved||n!=w->n)return 0;
 for(U i=0;i<n;i++)if(approved[i]!=w->frame[i])return 0;
 return 1;
}
U workspace_prepare(Work *w){
 W *line=API(0x4010b0,W*,void)();int argc=0;
 W **argv=API(0x401110,W**,W*,int*)(line,&argc);
 if(!argv)return 0;
 w->lock=0;w->app=0;w->frame=0;w->n=0;w->input=0;
#ifdef CAO_WIN_UNIFIED
 w->deps=0;w->depsbytes=0;w->depsn=0;
 int managed=argc==8&&(word(argv[1],"--fresh-managed")||word(argv[1],"--reviewed-managed"));
 if(managed||(argc==9&&(word(argv[1],"--fresh")||word(argv[1],"--reviewed")))){
  int fresh=word(argv[1],managed?"--fresh-managed":"--fresh"),di=managed?5:6;
  const B *source=0,*objects=0;U s=0,o=0,a=0;
  if(!resolver_prepare(argv[2],argv[3],fresh?0:argv[di],&source,&s,&w->depsbytes,&w->depsn,managed?&objects:0,managed?&o:0)||!s)return 0;
  B *abi=read_file(argv[4],4096,&a);if(!abi)return 0;
  if(!managed)objects=read_file(argv[5],FRAME_OBJECT_MAX,&o);
  if(!objects||!write_frame(w,source,s,abi,a,objects,o))return 0;
  if(fresh){w->deps=argv[di];w->lock=argv[di+1];}
  else if(!approved_frame(w,argv[di+1]))return 0;
  w->app=argv[di+2];
 }else
#endif
 if(argc==4&&word(argv[1],"--replay")){
  w->frame=read_file(argv[2],FRAME_MAX,&w->n);
  w->app=argv[3];
 }
#ifndef CAO_WIN_UNIFIED
 else if(argc==7&&(word(argv[1],"--fresh")||word(argv[1],"--reviewed"))){
  U s=0,a=0,o=0;
  B *source=read_file(argv[2],FRAME_MAX,&s),*abi=read_file(argv[3],4096,&a),*objects=read_file(argv[4],FRAME_OBJECT_MAX,&o);
  if(!source||!abi||!objects||!write_frame(w,source,s,abi,a,objects,o))return 0;
  if(word(argv[1],"--fresh"))w->lock=argv[5];
  else if(!approved_frame(w,argv[5]))return 0;
  w->app=argv[6];
 }
#endif
 else return 0;
 if(!w->frame||!w->n)return 0;
 w->input=clone_cwb3(w->frame,w->n);return w->input?w->n:0;
}
static Q create_file(const W *path){
 return API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(path,0x40000000u,0,0,1,0x80,0);
}
static int write_full(Q h,const B *p,U n){
 for(U at=0;at<n;){
  U w=0,want=n-at;if(want>65536)want=65536;
  if(!API(0x401090,int,Q,const void*,U,U*,void*)(h,p+at,want,&w,0)||!w||w>want)return 0;
  at+=w;
 }return 1;
}
static int close_file(Q h){return API(0x4010c0,int,Q)(h);}
static void remove_file(const W *p){API(0x4010c8,int,const W*)(p);}
/* Existing CWB3 and COFF checks have succeeded before this call. Output
 * files use CREATE_NEW and stay exclusively opened while being written.
 * Failure closes and removes only files this invocation created.
 * This is not crash-atomic multi-file publication. */
U workspace_publish(const Work *w,const B *prefix,U pn,const B *code,U cn,U pad){
 static const B zero[512]={0};
 if(!w->app||!pn||!cn||pad>=512)return 1;
#ifndef CAO_WIN_UNIFIED
 Q lock=~0ull,app=~0ull;
 if(w->lock){
  lock=create_file(w->lock);if(lock==~0ull)return 1;
 }
 app=create_file(w->app);
 if(app==~0ull){
  if(lock!=~0ull){close_file(lock);remove_file(w->lock);}
  return 1;
 }
 int ok=(lock==~0ull||write_full(lock,w->frame,w->n))&&write_full(app,prefix,pn)&&write_full(app,code,cn)&&write_full(app,zero,pad);
 if(!close_file(app))ok=0;
 if(lock!=~0ull&&!close_file(lock))ok=0;
 if(!ok){remove_file(w->app);if(lock!=~0ull)remove_file(w->lock);return 1;}
 return 0;
#else
 Q lock=~0ull,app=~0ull;
#ifdef CAO_WIN_UNIFIED
 Q deps=~0ull;
 if(w->deps){deps=create_file(w->deps);if(deps==~0ull)return 1;}
#endif
 if(w->lock){
  lock=create_file(w->lock);if(lock==~0ull)goto fail;
 }
 app=create_file(w->app);
 if(app==~0ull)goto fail;
 int ok=(lock==~0ull||write_full(lock,w->frame,w->n))&&write_full(app,prefix,pn)&&write_full(app,code,cn)&&write_full(app,zero,pad);
#ifdef CAO_WIN_UNIFIED
 if(deps!=~0ull&&!write_full(deps,w->depsbytes,w->depsn))ok=0;
 if(deps!=~0ull&&!close_file(deps))ok=0;
#endif
 if(!close_file(app))ok=0;
 if(lock!=~0ull&&!close_file(lock))ok=0;
 if(!ok){remove_file(w->app);if(lock!=~0ull)remove_file(w->lock);
#ifdef CAO_WIN_UNIFIED
 if(deps!=~0ull)remove_file(w->deps);
#endif
 return 1;}
 return 0;
 fail:
 if(lock!=~0ull){close_file(lock);remove_file(w->lock);}
#ifdef CAO_WIN_UNIFIED
 if(deps!=~0ull){close_file(deps);remove_file(w->deps);}
#endif
 return 1;
#endif
}
