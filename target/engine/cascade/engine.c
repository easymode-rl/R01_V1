#include <stdint.h>
#include <string.h>
#define API __declspec(dllexport)
typedef uint8_t U;
API void transition(int *w,U *out) {
 int sums[256]={0};
 for(int x=1;x<256;x++)sums[x]=sums[x&(x-1)]+w[__builtin_ctz(x)];
 for(int s=0;s<2;s++)for(int x=0;x<256;x++)out[(s<<8)|x]=sums[x]+s*w[8]>w[9];
}
static void independent(int*w,U*out){
 for(int x=0;x<256;x++){
  int total=0;for(int j=0;j<8;j++)total+=w[j]*((x>>j)&1);
  out[x]=total>w[9];out[x+256]=total+w[8]>w[9];
 }
}
API int grade(int*w,int n,int*ends,U*words,U*labels,U*prefix,int op,int alt){
 U t[512];if(alt)independent(w,t);else transition(w,t);
 int hits=0,offset=0;for(int i=0;i<n;i++){
  int y=0;while(offset<ends[i])y=t[256*y+words[offset++]];
  if(op>=0)y=(op>>(prefix[i]+2*y))&1;
  hits+=(y==labels[i]);
 }return hits;
}
API void grades(int*w,int n,int*ends,U*words,U*labels,U*prefix,int op,int alt,int*out,int bound){
 out[0]=grade(w,n,ends,words,labels,prefix,op,alt);
 for(int j=0;j<10;j++){int old=w[j],lo=j==9?(bound<=2?-19:-8*bound):-bound,hi=j==9?(bound<=2?18:8*bound):bound;
 static const int steps[6]={-1,1,-2,2,-4,4};
 int count=bound<=2?2:6;for(int t=0;t<count;t++){int v=old+steps[t];w[j]=v<lo?lo:v>hi?hi:v;
 out[1+j*count+t]=grade(w,n,ends,words,labels,prefix,op,alt);}w[j]=old;}
}
API int check(int k,U*trans,int*ops,U*target,U*ce,int*len,U*relation){
 static int queue[65536],parent[65536],edge[65536];static U seen[65536];int n=1;memset(seen,0,1u<<k);seen[0]=1;
 for(int i=0;i<n;i++)for(int x=0;x<256;x++){int s=queue[i],next=0,y=0;
 for(int j=0;j<k;j++){int b=trans[j*512+256*((s>>j)&1)+x];next|=b<<j;y=j?(ops[j]>>(y+2*b))&1:b;}
 relation[x]|=1<<y;if(y!=target[x]){int l=0;ce[l++]=x;while(i){ce[l++]=edge[i];i=parent[i];}*len=l;return 1;}
 if(!seen[next]){seen[next]=1;edge[n]=x;parent[n]=i;queue[n++]=next;}}
 return 0;
}

