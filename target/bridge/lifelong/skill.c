#include <stdint.h>
#include <stddef.h>

typedef uint8_t U;
#define API __declspec(dllexport)

static int bit(uint32_t word, unsigned i) {
    return (word >> i) & 1u;
}

static unsigned gate(const int *row, unsigned pins, int count, int replay) {
    int sum = 0;
    for (int i = 0; i < count; i++) {
        int j = replay ? count-1-i : i;
        if (bit(pins,j)) sum += row[j];
    }
    return sum > row[6];
}

static void table(const int *key, int recurrent, U *output, int replay) {
    if (recurrent) {
        for (unsigned pins=0; pins<64; pins++) {
            unsigned next = 0;
            for (int i=0; i<4; i++) next |= gate(key+7*i,pins,6,replay)<<i;
            output[pins] = next;
        }
    } else {
        for (unsigned x=0; x<4; x++) {
            unsigned pins = x|(gate(key,x,2,replay)<<2)|(gate(key+7,x,2,replay)<<3);
            output[x] = (gate(key+14,pins,4,replay)<<2)|(gate(key+21,pins,4,replay)<<3);
        }
    }
}

API void policies(const int *key, int recurrent, U *out) {
    table(key,recurrent,out,0);
}

static int score(const int *key, int recurrent, int task, int reset, const U *tapes,
                 const U *sensors, const uint16_t *world, int replay) {
    U outputs[64];
    table(key,recurrent,outputs,replay);
    int total = 0;
    for (int e=0; e<(task==0?1:32); e++) {
        unsigned s=reset,q=0;
        int ticks=0;
        for (; ticks<32; ticks++) {
            unsigned x=tapes[e*32+ticks];
            q=outputs[sensors[4*s+x]+(recurrent ? 4*q : 0)];
            unsigned row=world[16*s+4*x+(q>>2)];
            if (row & 128) break;
            s=row&63;
            total+=(task==0?10:4)*(row>>8);
        }
        total+=ticks;
        if (ticks==32 && task==2) total+=(s>=3);
    }
    return task==0?32*total:total;
}

API int grade(const int *key, int rec, int task, int reset, const U *tapes,
              const U *sensors, const uint16_t *world, int replay) {
    return score(key,rec,task,reset,tapes,sensors,world,replay);
}

API void scan(int *key, int rec, int task, int reset, const U *tapes,
              const U *sensors, const uint16_t *world, int replay,
              const U *slots, int count, int *scores) {
    const int steps[] = {-1,1,-2,2,-4,4};
    for (int i=0; i<count; i++) {
        int slot=slots[i],j=slot/6,old=key[j];
        int v=old+steps[slot%6],limit=(j%7==6) ? 64 : 8;
        key[j]=v>limit ? limit : v< -limit ? -limit : v;
        scores[i]=score(key,rec,task,reset,tapes,sensors,world,replay);
        key[j]=old;
    }
}

typedef int (*step_fn)(size_t,size_t,const int32_t *,const size_t *,const uint32_t *,
   const int32_t *,const size_t *,const uint32_t *,const int32_t *,const U *,const U *,U *);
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

static int fire(step_fn fn, const Net *n, const U *q, const U *x, U *out) {
    return fn(n->n,n->m,n->th,n->ro,n->rs,n->rw,n->io,n->is,n->iw,q,x,out);
}

API int rollout(step_fn fn, const Net *nets, int rec, int reset, const U *tapes,
                const U *sensors, const uint16_t *world, int episodes, uint32_t *out) {
    for (int e=0; e<episodes; e++) {
        unsigned s=reset;
        U q[4]={0}, alive=1;
        for (int t=0; t<32; t++) {
            int i=e*32+t;
            if (!alive) {out[i]=UINT32_MAX;continue;}
            unsigned x=tapes[i], pins=sensors[4*s+x];
            U input[4]={pins&1,(pins>>1)&1,0,0},dest[4]={0},zero[4]={0};
            unsigned action;
            if (rec) {
                if (fire(fn,nets,q,input,dest)) return 1;
                for (int j=0;j<4;j++) q[j]=dest[j];
                action=q[2]|q[3]<<1;
            } else {
                if (fire(fn,nets,zero,input,input+2)) return 2;
                if (fire(fn,nets+1,zero,input,dest)) return 3;
                action=dest[0]|dest[1]<<1;
                q[2]=dest[0];q[3]=dest[1];
            }
            unsigned row=world[16*s+4*x+action];
            unsigned internal=q[0]|q[1]<<1|q[2]<<2|q[3]<<3;
            out[i]=row|(internal<<16);
            if (row&128) alive=0;
            else s=row&63;
        }
    }
    return 0;
}
