#ifndef CAO_WIN64_IMPORT_LAYOUT_H
#define CAO_WIN64_IMPORT_LAYOUT_H
/* SPDX-License-Identifier: MIT
 * CWP7/8: original SDK IAT remains at 0x1080; all selected IAT
 * slots follow at 0x1120. Move lookup/descriptors/name pool after
 * the actual contiguous IAT. Text RVA follows the actual .idata pages.
 * The pool includes 32 bytes of original DLL names and 168 bytes of
 * original hint/name entries, followed by exact selected strings. */
typedef struct {U ilt,desc,names,size,raw,text;} ImportLayout;
static int import_layout(U n,Q strings,ImportLayout*p){
 if(!n)return 0;
 Q ilt=0x120ull+16ull*n,desc=ilt+160ull+16ull*n;
 Q names=desc+20ull*(3ull+n),size=names+200ull+strings;
 Q raw=alignq(size,512),text=0x1000ull+alignq(size,4096);
 if(text>=0x80000000ull||raw>~0u)return 0;
 p->ilt=(U)ilt;p->desc=(U)desc;p->names=(U)names;
 p->size=(U)size;p->raw=(U)raw;p->text=(U)text;return 1;
}
static int import_image_valid(const ImportLayout*p,Q rx,Q dl,Q mem,Q reloc){
 if(!rx||rx>~0u||dl>~0u||mem>~0u||dl>mem)return 0;
 Q image=(Q)p->text+alignq(128+rx,4096)+alignq(mem,4096)+alignq(reloc,4096);
 Q file=0x400ull+p->raw+alignq(128+rx,512)+alignq(dl,512)+alignq(reloc,512);
 return image<0x80000000ull&&file<=~0u;
}
#endif
