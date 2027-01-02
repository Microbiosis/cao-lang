#ifndef CAO_WIN64_IMPORT_INDEX_H
#define CAO_WIN64_IMPORT_INDEX_H
/* SPDX-License-Identifier: MIT
 * An independent exact key index. Index entries reference immutable 32-byte
 * canonical keys, NOT the output ordering. tag==0 selects a symbol name;
 * other tags identify a DLL+ordinal. Case normalization is performed by the
 * producer/validated by the writer before indexing. No hash collisions and
 * no insertion-order worst case: heapsort O(n log n), lookup O(log n). */
typedef struct {const B*key;U tag,row;} ImportKey;
static int import_key_order(const ImportKey*a,const ImportKey*b){
 if(a->tag!=b->tag)return a->tag<b->tag?-1:1;
 for(U i=0;i<32;i++)if(a->key[i]!=b->key[i])return a->key[i]<b->key[i]?-1:1;
 return 0;
}
static void import_key_sift(ImportKey*k,U root,U n){
 for(;;){
  if(root>=n/2)return;
  U c=2*root+1;
  if(c+1<n&&import_key_order(k+c,k+c+1)<0)c++;
  if(import_key_order(k+root,k+c)>=0)return;
  ImportKey t=k[root];k[root]=k[c];k[c]=t;root=c;
 }
}
static int import_keys_unique(ImportKey*k,U n){
 for(U i=n/2;i;i--)import_key_sift(k,i-1,n);
 for(U i=n;i>1;){--i;ImportKey t=k[0];k[0]=k[i];k[i]=t;import_key_sift(k,0,i);}
 for(U i=1;i<n;i++)if(!import_key_order(k+i-1,k+i))return 0;
 return 1;
}
static int import_key_find(const ImportKey*k,U n,const B*name){
 ImportKey q={name,0,0};U lo=0,hi=n;
 while(lo<hi){
  U mid=lo+(hi-lo)/2;
  if(import_key_order(k+mid,&q)<0)lo=mid+1;else hi=mid;
 }
 return lo<n&&!import_key_order(k+lo,&q)?(int)k[lo].row:-1;
}
/* COFF name slices may be longer than the fixed short-import record
 * or exactly eight bytes without a trailing NUL. Compare only within
 * the validated slice and reject longer names instead of truncating. */
static int import_key_find_slice(const ImportKey*k,U n,const B*name,U len){
 if(!len||len>31)return -1;
 U lo=0,hi=n;
 while(lo<hi){
  U m=lo+(hi-lo)/2,j=0;
  const B*p=k[m].key;
  while(j<len&&p[j]==name[j])j++;
  if(j==len){if(!p[j])return (int)k[m].row;hi=m;}
  else if(p[j]<name[j])lo=m+1;
  else hi=m;
 }
 return -1;
}
#endif
