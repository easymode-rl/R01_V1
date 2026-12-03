#include "vm.c"
__declspec(dllexport) int graph(Node*n,int count,Q keep,int cap,uint32_t*rows,Q*states){
 int *indices=calloc(2*cap,sizeof(int));int size=1;indices[0]=1;
 for(int i=0;i<size;i++)for(int x=0;x<256;x++){
  Q q;int y=step(n,count,states[i],x,&q,NULL);q&=keep;
  unsigned h=(unsigned)((q^(q>>21))*11400714819323198485ull>>32)%(2*cap);
  while(indices[h] && states[indices[h]-1]!=q)h=(h+1)%(2*cap);
  if(!indices[h]){if(size==cap){free(indices);return -1;}indices[h]=size+1;states[size++]=q;}
  rows[i*256+x]=((indices[h]-1)<<1)|y;
 }free(indices);return size;
}