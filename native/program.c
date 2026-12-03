#include <stdint.h>
#include <stddef.h>
#include <string.h>

typedef int (*step_fn)(size_t,size_t,const int32_t*,const size_t*,const uint32_t*,
                       const int32_t*,const size_t*,const uint32_t*,const int32_t*,
                       const uint8_t*,const uint8_t*,uint8_t*);
typedef struct {
    size_t n,m,tap;
    const int32_t *thresholds;
    const size_t *roff;
    const uint32_t *rsrc;
    const int32_t *rw;
    const size_t *ioff;
    const uint32_t *isrc;
    const int32_t *iw;
} network;
static int tick(step_fn step,const network *g,uint8_t *state,const uint8_t *input) {
    uint8_t next[5];
    int rc=step(g->n,g->m,g->thresholds,g->roff,g->rsrc,g->rw,g->ioff,g->isrc,g->iw,state,input,next);
    if(rc) return rc;
    memcpy(state,next,g->n);
    return 0;
}
/* Shared model descriptors and separate state for every instantiated slice. */
__declspec(dllexport) int execute(step_fn step, const network *nodes, const int *ks,
    int slices, int episodes, int length, const uint8_t *commands, uint64_t *words) {
    if(slices!=2 && slices!=4 && slices!=8) return 3;
    for(int ep=0;ep<episodes;ep++) {
        uint8_t state[9][160][5]={0};
        uint32_t reg=0;
        for(int t=0;t<length;t++) {
            int cmd=commands[ep*length+t];
            uint32_t next=0;
            int link=0;
            for(int mod=0;mod<=slices;mod++) {
                uint8_t pins[8]={(cmd>>1)&1,cmd&1,0,0,0,0,0,0};
                int at=0, nf=1, first=0, val=0;
                if(mod) {
                    pins[2]=cmd>>2; pins[3]=link;
                    for(int b=0;b<4;b++) pins[4+b]=(reg>>(4*(mod-1)+b))&1;
                    at=2*ks[0]-1; nf=5; first=1;
                }
                for(int j=0;j<nf;j++) {
                    int K=ks[first+j], out=0;
                    for(int i=0;i<K;i++) {
                        int idx=at+i; const network *net=nodes+idx;
                        if(tick(step,net,state[mod][idx],pins)) return 1;
                        int v=state[mod][idx][net->tap];
                        if(i==0) out=v;
                        else {
                            int g=at+K+i-1; uint8_t pair[2]={out,v};
                            for(int pulse=0;pulse<2;pulse++)
                                if(tick(step,nodes+g,state[mod][g],pair)) return 2;
                            out=state[mod][g][nodes[g].tap];
                        }
                    }
                    at+=2*K-1; val|=out<<j;
                }
                link=val&1;
                if(mod) next|=(uint32_t)(val>>1)<<(4*(mod-1));
            }
            reg=next; words[ep*length+t]=((uint64_t)reg<<1)|link;
        }
    }
    return 0;
}