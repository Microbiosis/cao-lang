// SPDX-License-Identifier: MIT
// Development reference, encoded in the Cao bound-driver emitter.
#include <elf.h>
#define DSO_LIMIT (16UL*1024*1024)
static _Alignas(8) unsigned char elf[DSO_LIMIT+1];
static U elf_size;
static const Elf64_Shdr *sections;
static U sh_count;
static const unsigned char *span(U off,U n) {
 return off<=elf_size && n<=elf_size-off ? elf+off : 0;
}
static const unsigned char *section(const Elf64_Shdr *s){
 return s->sh_type!=SHT_NOBITS ? span(s->sh_offset,s->sh_size) : 0;
}
static int open_elf(const char *path,int kind){
 long f=sc(2,(long)path,0xa0800,0); if(f<0)return 1;
 long end=sc(8,f,0,2);
 if(end<64||(U)end>DSO_LIMIT||sc(8,f,0,0)){sc(3,f,0,0);return 1;}
 elf_size=0;long n;
 while(elf_size<(U)end){
  n=sc(0,f,(long)elf+elf_size,(U)end-elf_size);
  if(n==-4)continue;
  if(n<=0)break;
  elf_size+=(U)n;
 }
 sc(3,f,0,0);
 if(elf_size!=(U)end)return 1;
 const Elf64_Ehdr *e=(const void*)elf;
 if(g(elf,7)!=0x010102464c457fUL||e->e_type!=kind||e->e_machine!=EM_X86_64||
    e->e_version!=EV_CURRENT||e->e_ehsize!=64)return 1;
 if(kind==ET_DYN)return 0; // Loader view; section headers are not used.
 if(e->e_shentsize!=64||!e->e_shnum||e->e_shnum>4096||(e->e_shoff&7))return 1;
 sh_count=e->e_shnum;sections=(const void*)span(e->e_shoff,sh_count*64);
 return !sections;
}
static const Elf64_Shdr *one(U type){
 const Elf64_Shdr *r=0;
 for(U i=0;i<sh_count;i++)if(sections[i].sh_type==type){
  if(r)return 0;r=sections+i;
 }
 return r;
}
static const char *str_at(const Elf64_Shdr *s,U off){
 if(!s||off>=s->sh_size)return 0;
 const unsigned char *p=section(s);if(!p)return 0;
 for(U i=off;i<s->sh_size;i++)if(!p[i])return (const char*)p+off;
 return 0;
}
static const Elf64_Shdr *strings(const Elf64_Shdr *s){
 return s&&s->sh_link<sh_count&&sections[s->sh_link].sh_type==SHT_STRTAB?sections+s->sh_link:0;
}
static const unsigned char *records(const Elf64_Shdr *s,U size){
 return s&&s->sh_size&&s->sh_entsize==size&&!(s->sh_size%size)?section(s):0;
}
static char imports[64][128],soname[8][128], versions[64][64];
static unsigned defined[64],needed[64],match[64],types[64],pointer_load[64],branch_reference[64],tls_reference[64],copy_reference[64],copy_size[64];
static U nimports,absolute_addend[64];
static int symbol_id(const char *name){
 for(U i=0;i<nimports;i++)if(equal(imports[i],name))return (int)i;
 if(nimports==64||!*name||join(imports[nimports],128,name,""))return -1;
 return (int)nimports++;
}
static int object_names(const char *path,int gather){
 if(open_elf(path,ET_REL))return 1;
 const Elf64_Shdr *s=one(SHT_SYMTAB),*names=strings(s);
 const unsigned char *p=records(s,24);
 if(!p||!names||s->sh_size>4096*24)return 1;
 unsigned char referenced[4096]={0};
 U addends[4096]={0};
 if(gather)for(U j=0;j<sh_count;j++){
  const Elf64_Shdr *r=sections+j;
  if(r->sh_type!=SHT_RELA||r->sh_link!=(U)(s-sections)||!r->sh_size)continue;
  const unsigned char *rel=records(r,24);
  if(!rel||r->sh_size>65536*24||r->sh_info>=sh_count)return 1;
  if(!(sections[r->sh_info].sh_flags&SHF_ALLOC))continue;
  for(U k=0;k<r->sh_size;k+=24){
   U sym=g(rel+k+12,4);
   if(sym>=s->sh_size/24)return 1;
   U kind=g(rel+k+8,4);
   if(kind!=R_X86_64_NONE)referenced[sym]|=1;
   if(kind==R_X86_64_PC32&&(sections[r->sh_info].sh_flags&SHF_EXECINSTR))referenced[sym]|=16;
   else if((kind==R_X86_64_REX_GOTPCRELX||kind==R_X86_64_GOTPCREL)&&(sections[r->sh_info].sh_flags&SHF_EXECINSTR))referenced[sym]|=64;
   else if(kind==R_X86_64_64&&(sections[r->sh_info].sh_flags&SHF_WRITE)&&sections[r->sh_info].sh_type==SHT_PROGBITS)referenced[sym]|=64;
   else if(kind!=R_X86_64_NONE)referenced[sym]|=32;
   if((sections[r->sh_info].sh_flags&SHF_EXECINSTR)&&
      (kind==R_X86_64_PLT32||kind==R_X86_64_PC32||kind==R_X86_64_GOTPCRELX||kind==R_X86_64_GOTPCREL)){
    U site=g(rel+k,8);const Elf64_Shdr *target=sections+r->sh_info;const unsigned char *code=section(target);
    if(code&&site<=target->sh_size&&
       ((kind==R_X86_64_PLT32)||(kind==R_X86_64_PC32&&site>=1&&(code[site-1]==0xe8||code[site-1]==0xe9))||
        ((kind==R_X86_64_GOTPCRELX||kind==R_X86_64_GOTPCREL)&&site>=2&&code[site-2]==0xff&&(code[site-1]==0x15||code[site-1]==0x25))))
     referenced[sym]|=128;
   }

   if(kind==R_X86_64_GOTTPOFF)referenced[sym]|=4;
   else if(kind!=R_X86_64_NONE)referenced[sym]|=8;
   // An initialized writable address cell also requires the combined
   // import marker, even when there is no MOV-taking load.
   if(kind==R_X86_64_64&&(sections[r->sh_info].sh_flags&SHF_WRITE)&&sections[r->sh_info].sh_type==SHT_PROGBITS)
   {
     referenced[sym]|=2;
     U a=g(rel+k+16,8);if(a>addends[sym])addends[sym]=a;
   }
   // Preserve address-taking MOV loads for strongly bound functions. The
   // prelinker independently validates opcode, addend and patch extent.
   if(kind==R_X86_64_REX_GOTPCRELX||kind==R_X86_64_GOTPCREL){
    U site=g(rel+k,8);const Elf64_Shdr *target=sections+r->sh_info;
    const unsigned char *code=section(target);
    if(code&&site>=3&&site<=target->sh_size&&
       (code[site-3]&0xfb)==0x48&&code[site-2]==0x8b&&(code[site-1]&0xc7)==5)
     referenced[sym]|=2;
   }
  }
 }
 for(U k=24;k<s->sh_size;k+=24){
  U kind=p[k+4]&15,binding=p[k+4]>>4,sect=g(p+k+6,2);
  if(binding!=STB_GLOBAL&&binding!=STB_WEAK)continue;
  if(gather!=(sect==SHN_UNDEF))continue;
  const char *name=str_at(names,g(p+k,4));if(!name)return 1;
  if(gather){
   if(!referenced[k/24])continue;
   if(kind!=STT_FUNC&&kind!=STT_OBJECT&&kind!=STT_NOTYPE&&kind!=STT_TLS)return 1;
   unsigned mode=binding==STB_WEAK?2:1;
   int i=symbol_id(name);if(i<0||(needed[i]&&needed[i]!=mode))return 1;needed[i]=mode;
   if(referenced[k/24]&2)pointer_load[i]=1;
   if(referenced[k/24]&128)branch_reference[i]=1;
   tls_reference[i]|=referenced[k/24]&12;
   copy_reference[i]|=referenced[k/24]&112;
   if(addends[k/24]>absolute_addend[i])absolute_addend[i]=addends[k/24];
   if(kind!=STT_NOTYPE){
    if(types[i]&&types[i]!=kind)return 1;
    types[i]=(unsigned)kind;
   }
  }else for(U i=0;i<nimports;i++)if(equal(imports[i],name))defined[i]=1;
 }
 return 0;
}
static const char *version_name(const Elf64_Shdr *vd,const Elf64_Shdr *names,U want){
 const unsigned char *data=vd&&strings(vd)==names?section(vd):0;
 if(!data||vd->sh_info>2048)return 0;
 const char *result=0;
 U off=0;
 for(U i=0;i<vd->sh_info;i++){
  if(off>vd->sh_size||vd->sh_size-off<20)return 0;
  const unsigned char *p=data+off;
  U aux=g(p+12,4),next=g(p+16,4);
  if(g(p,2)!=1||!g(p+6,2)||aux<20||aux>vd->sh_size-off||vd->sh_size-off-aux<8)return 0;
  if(g(p+4,2)==want){
   if(result)return 0;
   result=str_at(names,g(p+aux,4));
   if(!result||!*result)return 0;
  }
  if(i+1==vd->sh_info){if(next)return 0;break;}
  if(next<20||next>vd->sh_size-off)return 0;
  off+=next;
 }
 return result;
}
static int base_eq(const char *sym,const char *request){
 while(*sym&&*sym==*request){sym++;request++;}
 return !*sym&&(!*request||*request=='@');
}
static const char *requested_version(const char *s){
 while(*s&&*s!='@')s++;
 return *s?s+1:0;
}
static const Elf64_Phdr *phdr;
static U phnum;
static Elf64_Shdr view[6];
// Return a unique file-backed interpretation of a dynamic virtual address.
static U map_va(U va,U need,U *avail){
 U result=~0UL;
 for(U i=0;i<phnum;i++){
  const Elf64_Phdr *p=phdr+i;
  if(p->p_type!=PT_LOAD||va<p->p_vaddr)continue;
  U delta=va-p->p_vaddr;
  if(delta>=p->p_filesz||need>p->p_filesz-delta)continue;
  if(result!=~0UL)return ~0UL;
  result=p->p_offset+delta;
  if(avail)*avail=p->p_filesz-delta;
 }
 return result;
}
static U gnu_symbols(U addr){
 U len=0,off=map_va(addr,16,&len);
 if(off==~0UL)return 0;
 const unsigned char *p=elf+off;
 U buckets=g(p,4),first=g(p+4,4),bloom=g(p+8,4);
 if(!buckets||buckets>65536||!first||first>65536||!bloom||bloom>65536||
    (bloom&(bloom-1))||g(p+12,4)>=64)return 0;
 U bo=16+8*bloom,co=bo+4*buckets;
 if(co>len)return 0;
 U last=0;
 for(U i=0;i<buckets;i++){
  U b=g(p+bo+i*4,4);
  if(b&&(b<first||b>=65536||(b-first)>=(len-co)/4))return 0;
  if(b>last)last=b;
 }
 if(!last)return first;
 for(U i=last;i<65536&&(i-first)<(len-co)/4;i++)
  if(g(p+co+4*(i-first),4)&1)return i+1;
 return 0;
}
static void row(U index,U type,U off,U size,U entsize,U link,U info){
 Elf64_Shdr *p=view+index;
 p->sh_type=(Elf64_Word)type;p->sh_offset=off;p->sh_size=size;
 p->sh_entsize=entsize;p->sh_link=(Elf64_Word)link;p->sh_info=(Elf64_Word)info;
}
static int loader_view(void){
 const Elf64_Ehdr *e=(const void*)elf;
 phnum=e->e_phnum;
 if(!phnum||phnum>256||e->e_phentsize!=56||(e->e_phoff&7))return 1;
 phdr=(const void*)span(e->e_phoff,phnum*56);
 if(!phdr)return 1;
 const Elf64_Phdr *dy=0;
 for(U i=0;i<phnum;i++){
  const Elf64_Phdr *p=phdr+i;
  if(p->p_type==PT_DYNAMIC){if(dy)return 1;dy=p;}
  if(p->p_type==PT_LOAD&&(!span(p->p_offset,p->p_filesz)||
      p->p_filesz>p->p_memsz||p->p_memsz>~0UL-p->p_vaddr))return 1;
 }
 if(!dy||!dy->p_filesz||dy->p_filesz>65536||(dy->p_filesz%16)||
    map_va(dy->p_vaddr,dy->p_filesz,0)!=dy->p_offset||dy->p_offset==~0UL)return 1;
 U tags[]={DT_STRTAB,DT_STRSZ,DT_SYMTAB,DT_SYMENT,DT_HASH,DT_GNU_HASH,DT_VERSYM,DT_VERDEF,DT_VERDEFNUM};
 U values[9]={0},seen=0;int terminated=0;
 for(U i=0;i<dy->p_filesz;i+=16){
  const unsigned char *p=elf+dy->p_offset+i;
  U tag=g(p,8);
  if(tag==DT_NULL){terminated=1;break;}
  for(U j=0;j<9;j++)if(tag==tags[j]){
   if(seen&(1UL<<j))return 1;
   seen|=1UL<<j;values[j]=g(p+8,8);
  }
 }
 if(!terminated||(seen&15)!=15||!values[1]||values[3]!=24||!(seen&48))return 1;
 U n=0;
 if(seen&16){
  U off=map_va(values[4],8,0);if(off==~0UL)return 1;
  U nb=g(elf+off,4);n=g(elf+off+4,4);
  if(!nb||nb>65536||!n||n>65536||map_va(values[4],8+4*(nb+n),0)==~0UL)return 1;
 }
 if(seen&32){
  U m=gnu_symbols(values[5]);
  if(!m||(n&&m!=n))return 1;
  n=m;
 }
 U st=map_va(values[0],values[1],0),sy=map_va(values[2],24*n,0);
 if(st==~0UL||sy==~0UL)return 1;
 row(1,SHT_STRTAB,st,values[1],0,0,0);
 row(2,SHT_DYNSYM,sy,24*n,24,1,0);
 row(3,SHT_DYNAMIC,dy->p_offset,dy->p_filesz,16,1,0);
 row(4,SHT_NULL,0,0,0,0,0);row(5,SHT_NULL,0,0,0,0,0);
 if(seen&64){
  U vs=map_va(values[6],2*n,0);if(vs==~0UL)return 1;
  row(4,SHT_GNU_versym,vs,2*n,2,2,0);
 }
 if(seen&384){
  if((seen&384)!=384||!(seen&64)||!values[8]||values[8]>2048)return 1;
  U len=0,vd=map_va(values[7],20,&len);if(vd==~0UL)return 1;
  row(5,SHT_GNU_verdef,vd,len,0,1,values[8]);
 }
 sections=view;sh_count=6;return 0;
}
// ELF TLS symbol values are offsets within the module TLS template,
// not ordinary virtual addresses. Require one valid PT_TLS and its extent.
static int tls_export(U off,U size){
 const Elf64_Phdr *tls=0;
 for(U i=0;i<phnum;i++)if(phdr[i].p_type==PT_TLS){
  if(tls)return 0;tls=phdr+i;
 }
 return tls&&size&&tls->p_align&&!(tls->p_align&(tls->p_align-1))&&
  tls->p_filesz<=tls->p_memsz&&off<tls->p_memsz&&size<=tls->p_memsz-off&&
  tls->p_memsz<=~0UL-tls->p_vaddr&&
  (!tls->p_filesz||map_va(tls->p_vaddr,tls->p_filesz,0)==tls->p_offset);
}
// The narrow copy profile accepts a single default-visible, naturally
// aligned 1/2/4/8-byte strong data export in one writable load segment,
// including zero-filled data. A protected or absolute export is invalid.
static int copy_export(U addr,U size){
 if((size!=1&&size!=2&&size!=4&&size!=8)||(addr&(size-1)))return 0;
 U found=0;for(U i=0;i<phnum;i++){
  const Elf64_Phdr *p=phdr+i;
  if(p->p_type!=PT_LOAD||(p->p_flags&PF_W)==0||addr<p->p_vaddr)continue;
  U off=addr-p->p_vaddr;
  if(off<=p->p_memsz&&size<=p->p_memsz-off)found++;
 }
 return found==1;
}
static int dso_exports(const char *path,const char *original,U lib){
 if(open_elf(path,ET_DYN)||loader_view())return 1;
 const Elf64_Shdr *s=one(SHT_DYNSYM),*d=one(SHT_DYNAMIC),*names=strings(s);
 const unsigned char *p=records(s,24),*entries=records(d,16);
 if(!p||!entries||!names||strings(d)!=names||s->sh_size>65536*24||d->sh_size>65536)return 1;
 const char *name=0; int terminated=0;
 for(U i=0;i<d->sh_size;i+=16){
  U tag=g(entries+i,8);
  if(tag==DT_NULL){terminated=1;break;}
  if(tag==DT_SONAME){if(name)return 1;name=str_at(names,g(entries+i+8,8));if(!name)return 1;}
 }
 // A DSO without DT_SONAME uses its supplied filename, never its build path.
 // An invalid or duplicate explicit DT_SONAME is still an error.
 if(!name){
  name=original;
  for(const char *c=original;*c;c++)if(*c=='/')name=c+1;
 }
 if(!*name||!terminated||join(soname[lib],128,name,""))return 1;
 for(const char *c=name;*c;c++)
  if(!((*c>='a'&&*c<='z')||(*c>='A'&&*c<='Z')||(*c>='0'&&*c<='9')||*c=='.'||*c=='_'||*c=='-'))return 1;
 for(U j=0;j<lib;j++)if(equal(soname[lib],soname[j]))return 1;
 const unsigned char *ver=0;
 for(U j=0;j<sh_count;j++)if(sections[j].sh_type==SHT_GNU_versym){
  const Elf64_Shdr *x=sections+j;
  if(ver||x->sh_link!=(U)(s-sections)||x->sh_size!=s->sh_size/12||!(ver=records(x,2)))return 1;
 }
 const Elf64_Shdr *vd=one(SHT_GNU_verdef);
 for(U k=24;k<s->sh_size;k+=24){
  U bind=p[k+4]>>4,kind=p[k+4]&15,vis=p[k+5]&3;
  // The runtime loader resolves a shared GNU IFUNC before the callable GOT slot is used.
  if(kind==STT_GNU_IFUNC)kind=STT_FUNC;
  if(!g(p+k+6,2)||(bind!=STB_GLOBAL&&bind!=STB_WEAK)||(vis!=STV_DEFAULT&&vis!=STV_PROTECTED))continue;
  const char *sym=str_at(names,g(p+k,4));if(!sym)return 1;
  for(U i=0;i<nimports;i++)if(needed[i]&&!defined[i]&&base_eq(sym,imports[i])){
   U vindex=ver?g(ver+2*(k/24),2):VER_NDX_GLOBAL;
   const char *wanted=requested_version(imports[i]);
   if(!vindex||(!wanted&&(vindex&0x8000)))continue;
   U actual=vindex&0x7fff;
   const char *version=actual>1?version_name(vd,names,actual):"-";
   if(!version)return 1;
   // Explicit weak version requirements must match a pinned export.
   // Unversioned optional lookups cannot silently acquire a version.
   if(wanted&&(actual<=1||!equal(wanted,version)))continue;
   if(needed[i]==2&&!wanted&&actual>1)return 1;
   // A unique weak definition is valid; competing definitions are still ambiguous.
   if(match[i]||(kind!=STT_FUNC&&kind!=STT_OBJECT&&kind!=STT_TLS)||
      (types[i]&&types[i]!=kind)||join(versions[i],64,version,""))return 1;
   if(kind==STT_TLS){
    if(needed[i]!=1||tls_reference[i]!=4||!tls_export(g(p+k+8,8),g(p+k+16,8)))return 1;
   }else if(tls_reference[i]&4)return 1;
   if(kind==STT_OBJECT&&(copy_reference[i]&16)){
    U size=g(p+k+16,8);
    if(needed[i]!=1||bind!=STB_GLOBAL||vis!=STV_DEFAULT||(copy_reference[i]&32)||
       g(p+k+6,2)>=SHN_LORESERVE||!copy_export(g(p+k+8,8),size))return 1;
    copy_size[i]=(unsigned)size;
   }
   if(absolute_addend[i]&&(needed[i]!=1||kind!=STT_OBJECT||absolute_addend[i]>0x7fffffffUL||absolute_addend[i]>=g(p+k+16,8)))return 1;
   match[i]=(unsigned)lib+1; types[i]=(unsigned)kind;
  }
 }
 return 0;
}
static char link_name[8][129], elf_name[8][128];
static int discover(const char*const *v,int count,int libs,const char **dso,const char **original,
                    const char **pnames,const char **dynamic){
 for(int phase=1;phase>=0;phase--)for(int i=0;i<count;i++)if(object_names(v[8+2*i],phase))return -1;
 for(int i=0;i<libs;i++)if(dso_exports(dso[i],original[i],i))return -1;
 int dyn=0;unsigned used=0;
 for(U i=0;i<nimports;i++)if(needed[i]&&!defined[i]){
  const int weak=needed[i]==2;
  const int tls=types[i]==STT_TLS;
  if((tls_reference[i]&4)&&(!tls||weak||!match[i]||tls_reference[i]!=4))return -1;
  if(tls&&tls_reference[i]!=4)return -1;
  if((!match[i]&&(!weak||requested_version(imports[i])))||dyn==8)return -1;
  if(match[i])used|=1U<<(match[i]-1);
  const int object=types[i]==STT_OBJECT;
  const int func_pointer=!weak&&!object&&pointer_load[i];
  const int weak_call=weak&&branch_reference[i];
  if(weak_call&&types[i]!=STT_FUNC)return -1;
  if(join(link_name[dyn],129,tls?"~":copy_size[i]==1?":":copy_size[i]==2?";":copy_size[i]==4?"^":copy_size[i]==8?"%":weak_call?"&":weak?"?":object?"+":func_pointer?"!":"",imports[i]))return -1;
  U end=0;
  for(;imports[i][end]&&imports[i][end]!='@';end++)elf_name[dyn][end]=imports[i][end];
  elf_name[dyn][end]=0;
  pnames[dyn]=link_name[dyn];
  // An unmatched weak lookup adds no new DT_NEEDED: attach its record
  // to an already supplied library while the actual lookup is unscoped.
  // Every supplied library still has to satisfy a real match below.
  dynamic[4*dyn]=soname[match[i]?match[i]-1:0];
  dynamic[4*dyn+1]=elf_name[dyn];
  dynamic[4*dyn+2]=tls?"tls":copy_size[i]==1?"copy1":copy_size[i]==2?"copy2":copy_size[i]==4?"copy4":copy_size[i]==8?"copy8":weak_call?"weak-call":weak?(object?"weak-object":types[i]==STT_FUNC?"weak-func":"weak-notype"):object?"object":func_pointer?"func-pointer":"func";
  dynamic[4*dyn+3]=match[i]?versions[i]:"-";
  dyn++;
 }
 if(used!=(1U<<libs)-1)return -1;
 return dyn;
}
