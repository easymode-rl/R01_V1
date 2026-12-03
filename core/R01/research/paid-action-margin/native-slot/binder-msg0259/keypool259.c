/* Fixed key-only shortlist; the canonical binder still determines every body's bound output. */
#include <stdint.h>
#include <stdlib.h>
#include <limits.h>
typedef struct { int id, score; uint32_t column; } Member;
typedef struct { int a, b, op, score; } Pair;

__declspec(dllexport) void project259(int n, const uint8_t *columns, uint32_t *out) {
    for (int j=0;j<n;j++) {
        uint32_t column=0;
        for (int k=0;k<32;k++) column|=(uint32_t)columns[k*n+j]<<k;
        out[j]=column;
    }
}
static int member_order(const void *a,const void *b) {
    const Member *x=a,*y=b;
    if(x->score!=y->score)return y->score-x->score;
    return x->id-y->id;
}
static int ahead(Pair x,Pair y) {
    if(x.score!=y.score)return x.score>y.score;
    if(x.a!=y.a)return x.a<y.a;
    return x.b<y.b;
}
__declspec(dllexport) int screen259(uint32_t cue,int n,const int *ids,const uint32_t *columns,Member *pool,Pair *top) {
    if(n<64||n>256)return -1;
    Member members[256];
    for(int j=0;j<n;j++) {
        int distance=__builtin_popcount(cue^columns[j]);
        members[j]=(Member){ids[j],abs(32-2*distance),columns[j]};
    }
    qsort(members,(size_t)n,sizeof(Member),member_order);
    for(int j=0;j<64;j++)pool[j]=members[j];
    for(int j=0;j<4;j++)top[j]=(Pair){INT_MAX,INT_MAX,0,-1};
    int tested=0;
    for(int i=0;i<64;i++)for(int j=i+1;j<64;j++) {
        const Member *a=pool+i,*b=pool+j;
        if(a->id>b->id){const Member *tmp=a;a=b;b=tmp;}
        uint32_t x=a->column,y=b->column;
        uint32_t atoms[4]={~x&~y,x&~y,~x&y,x&y};
        Pair best={a->id,b->id,0,-1};
        for(int t=0;t<16;t++) {
            uint32_t prediction=0;
            for(int k=0;k<4;k++)if(t>>k&1)prediction|=atoms[k];
            int score=32-__builtin_popcount(prediction^cue);
            if(score>best.score){best.score=score;best.op=t;}
        }
        tested+=16;
        for(int k=0;k<4;k++)if(ahead(best,top[k])){
            for(int z=3;z>k;z--)top[z]=top[z-1];
            top[k]=best;break;
        }
    }
    return tested;
}
