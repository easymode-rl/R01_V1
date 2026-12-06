#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define API __declspec(dllexport)
typedef uint8_t Bit;
typedef struct {
    size_t n,m;
    const int32_t *th;
    const size_t *ro;
    const uint32_t *rs;
    const int32_t *rw;
    const size_t *io;
    const uint32_t *is;
    const int32_t *iw;
} Net;
typedef struct { unsigned first,width; } Chain;
typedef int (*Step)(size_t,size_t,const int32_t*,const size_t*,const uint32_t*,
                    const int32_t*,const size_t*,const uint32_t*,const int32_t*,
                    const Bit*,const Bit*,Bit*);
typedef int (*Sequence)(size_t,size_t,size_t,const int32_t*,const size_t*,const uint32_t*,
                       const int32_t*,const size_t*,const uint32_t*,const int32_t*,
                       const Bit*,const Bit*,Bit*);
typedef int (*Higher)(unsigned,unsigned);
typedef struct { uint64_t value,label; uint32_t address,reset; } Ballot;
enum {XOR,XNOR,OR,SET,CLEAR,LATCH,CMP3,CMP1,CUTOFF,COMPARE,REGISTER};

static int step(Step fn,const Net *g,const Bit *state,const Bit *pins,Bit *out) {
    return fn(g->n,g->m,g->th,g->ro,g->rs,g->rw,g->io,g->is,g->iw,state,pins,out);
}

static Bit feat(Step fn,const Net *g,const Chain c,const unsigned *taps,
                unsigned word,int *err) {
    Bit pins[8]={word&1,(word>>1)&1,(word>>2)&1,(word>>3)&1,
                 (word>>4)&1,(word>>5)&1,(word>>6)&1,(word>>7)&1};
    Bit old[8]={0},result[8]={0},bind[8]={0};
    *err|=step(fn,g+c.first,old,pins,result);
    Bit out=result[0];
    for (unsigned i=1;i<c.width;i++) {
        *err|=step(fn,g+c.first+i,old,pins,result);
        Bit pair[2]={out,result[0]};
        unsigned position=c.first+c.width+i-1;
        *err|=step(fn,g+position,old,pair,bind);
        *err|=step(fn,g+position,bind,pair,result);
        out=result[taps[position]];
    }
    return out;
}

static int fresh_vote(Step fn,const Net *nets,const Chain *parts,const unsigned *taps,
                      Bit *state,const Bit *frame) {
    Bit xor_bits[64],xnor_bits[64],hi[32],lo[32],decision[64],take,commands[82],updated[41];
    static const Bit zero[64]={0};
    int error=0;
    for (unsigned j=0;j<64;j++) {
        unsigned word=frame[j]|(frame[64+j]<<1);
        xor_bits[j]=feat(fn,nets,parts[XOR],taps,word,&error);
        xnor_bits[j]=feat(fn,nets,parts[XNOR],taps,word,&error);
    }
    error|=step(fn,nets+parts[CUTOFF].first,zero,xor_bits,hi);
    error|=step(fn,nets+parts[CUTOFF].first,zero,xnor_bits,lo);
    for (unsigned j=0;j<32;j++)
        decision[j]=feat(fn,nets,parts[OR],taps,hi[j]|(lo[j]<<1),&error);
    memcpy(decision+32,state,32);
    error|=step(fn,nets+parts[COMPARE].first,zero,decision,&take);
    memcpy(decision+32,frame+128,8);
    decision[40]=hi[0];
    for (unsigned j=0;j<41;j++) {
        unsigned word=take|(decision[j]<<1);
        commands[2*j]=feat(fn,nets,parts[SET],taps,word,&error);
        commands[2*j+1]=feat(fn,nets,parts[CLEAR],taps,word,&error);
    }
    error|=step(fn,nets+parts[REGISTER].first,state,commands,updated);
    memcpy(state,updated,sizeof(updated));
    return error;
}

API int choose_batch(Step fn,Sequence run,const Net *deployed,const Net *nets,
                     const Chain *parts,const unsigned *taps,
                     const Ballot *ballots,size_t count,uint64_t *result) {
    Bit state[485]={0},next[485]={0},frames[5][136];
    if (deployed && deployed->n>485) return -1;
    for (size_t i=0;i<count;i++) {
        const Ballot *vote=ballots+i;
        if (vote->reset) memset(state,0,sizeof(state));
        for (unsigned j=0;j<64;j++) {
            frames[0][j]=(vote->value>>j)&1;
            frames[0][64+j]=(vote->label>>j)&1;
        }
        for (unsigned j=0;j<8;j++) frames[0][128+j]=(vote->address>>j)&1;
        if (deployed) {
            const Net *g=deployed;
            for (unsigned j=1;j<5;j++) memcpy(frames[j],frames[0],136);
            if (run(g->n,g->m,5,g->th,g->ro,g->rs,g->rw,g->io,g->is,g->iw,
                    state,frames[0],next)) return -2;
            memcpy(state,next,g->n);
        } else if (fresh_vote(fn,nets,parts,taps,state,frames[0])) return -3;
        uint64_t word=0;
        for (unsigned j=0;j<41;j++) word|=(uint64_t)state[j]<<j;
        result[i]=word;
    }
    return 0;
}

API unsigned score_vote(Step fn,const Net *nets,const Chain *parts,
                        const unsigned *taps,unsigned a,unsigned b) {
    Bit greater=0;
    int error=0;
    do {
        unsigned raw=(a&7)|((b&7)<<3)|(greater<<6);
        greater=feat(fn,nets,parts[CMP3],taps,raw,&error);
        a>>=3;
        b>>=3;
    } while (a||b);
    return error?255:greater;
}

API int score_batch(Step fn,const Net *nets,const Chain *parts,const unsigned *taps,
                    Higher incumbent,const uint32_t *pairs,size_t count,Bit *result) {
    for (size_t j=0;j<count;j++) {
        unsigned a=pairs[2*j],b=pairs[2*j+1];
        result[j]=incumbent?(Bit)incumbent(a,b):(Bit)score_vote(fn,nets,parts,taps,a,b);
        if (result[j]>1) return -1;
    }
    return 0;
}
