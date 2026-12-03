#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char U;
typedef uint64_t Q;
/* Each instruction writes one tapped bit. States of independent recurrent motifs
   occupy disjoint packed fields. A Boolean instruction references earlier taps. */
typedef struct {int m,off,mask,tap,shift,a,b,op; U tab[512];} Node;
__declspec(dllexport) int step(const Node*n,int count,Q s,int x,Q *next,int *outputs){
 int v[256]; Q q=0;
 for(int i=0;i<count;i++){
  const Node *p=n+i;
  if(!p->m){v[i]=(p->op>>(v[p->a]+2*v[p->b]))&1;continue;}
  int idx=(((s>>p->off)&p->mask)<<p->m)|((x>>p->shift)&((1<<p->m)-1));
  int b=p->tab[idx];q|=(Q)b<<p->off;v[i]=b>>p->tap&1;
 }
 *next=q;return outputs?(v[outputs[0]]|v[outputs[1]]<<1|v[outputs[2]]<<2|v[outputs[3]]<<3):v[count-1];
}
#define CAP 65536
__declspec(dllexport) int witness(const Node*n,int count,const U *truth,U *ce,int *depth,U *possible){
 Q *states=calloc(CAP,sizeof(Q));int *indices=calloc(2*CAP,sizeof(int)),*parent=calloc(CAP,sizeof(int));U*edge=calloc(CAP,1);
 int size=1,ans=0;indices[0]=1;
 for(int i=0;i<size;i++) for(int x=0;x<256;x++){
  Q q;int y=step(n,count,states[i],x,&q,NULL);possible[x]|=1<<y;
  if(y!=truth[x]){int j=i,d=0;ce[d++]=x;while(j){ce[d++]=edge[j];j=parent[j];}*depth=d;ans=1;goto end;}
  unsigned h=(unsigned)((q^(q>>21))*11400714819323198485ull>>(64-17));
  while(indices[h] && states[indices[h]-1]!=q)h=(h+1)%(2*CAP);
  if(!indices[h]){if(size==CAP){ans=-1;goto end;}indices[h]=size+1;parent[size]=i;edge[size]=x;states[size++]=q;}
 }
 end:free(states);free(indices);free(parent);free(edge);return ans;
}