/* Fixed-weight forward path of the deployed five-cell starter sampler. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {unsigned nc,ne,cap;uint32_t*s,*d;int8_t*w;int32_t*t;} nc207_builder;
static void nc207_fail(const char*m){fprintf(stderr,"nativecompare207: %s\n",m);exit(207);}
static unsigned nc207_node(nc207_builder*b,int threshold){unsigned id=b->nc++;b->t=realloc(b->t,b->nc*sizeof(*b->t));if(!b->t)nc207_fail("node memory");b->t[id]=threshold;return id;}
static void nc207_edge(nc207_builder*b,unsigned s,unsigned d,int weight){
 while(weight){int part=weight>64?64:weight<-64?-64:weight;if(b->ne==b->cap){b->cap=b->cap?2*b->cap:1024;b->s=realloc(b->s,b->cap*4);b->d=realloc(b->d,b->cap*4);b->w=realloc(b->w,b->cap);if(!b->s||!b->d||!b->w)nc207_fail("edge memory");}unsigned e=b->ne++;b->s[e]=s;b->d[e]=d;b->w[e]=part;weight-=part;}
}
static unsigned na208_copy(nc207_builder*b,unsigned x){unsigned q=nc207_node(b,0);nc207_edge(b,x,q,1);return q;}
static unsigned na208_not(nc207_builder*b,unsigned x){unsigned q=nc207_node(b,-1);nc207_edge(b,x,q,-1);return q;}
static unsigned na208_and(nc207_builder*b,unsigned x,unsigned y){unsigned q=nc207_node(b,1);nc207_edge(b,x,q,1);nc207_edge(b,y,q,1);return q;}
static unsigned na208_or(nc207_builder*b,unsigned x,unsigned y){unsigned q=nc207_node(b,0);nc207_edge(b,x,q,1);nc207_edge(b,y,q,1);return q;}
static unsigned na208_xor(nc207_builder*b,unsigned x,unsigned y){unsigned any=na208_or(b,x,y),both=na208_and(b,x,y),q=nc207_node(b,0);nc207_edge(b,any,q,1);nc207_edge(b,both,q,-1);return q;}
static void na208_store(nc207_builder*b,unsigned q,unsigned x,unsigned load){unsigned set=na208_and(b,x,load),clear=nc207_node(b,0);nc207_edge(b,load,clear,1);nc207_edge(b,x,clear,-1);nc207_edge(b,q,q,1);nc207_edge(b,set,q,1);nc207_edge(b,clear,q,-1);}
static unsigned na208_reg(nc207_builder*b,unsigned x,unsigned load){unsigned q=nc207_node(b,0);na208_store(b,q,x,load);return q;}

typedef struct {
    nc207_builder graph;
    uint8_t *state;
    int32_t *sums;
} forward_network;

static void finish256(nc207_builder *builder, forward_network *network, unsigned inputs) {
    (void)inputs;
    network->graph = *builder;
    network->state = calloc(builder->nc, sizeof(*network->state));
    network->sums = calloc(builder->nc, sizeof(*network->sums));
    if (!network->state || !network->sums) nc207_fail("allocation");
}

static int rbla04c_tick(forward_network *network, const uint8_t *input) {
    const nc207_builder *g = &network->graph;
    memset(network->sums, 0, g->nc * sizeof(*network->sums));
    for (unsigned edge = 0; edge < g->ne; ++edge) {
        uint32_t source = g->s[edge];
        int bit = source >= 0x80000000u ? input[source - 0x80000000u] : network->state[source];
        if (bit) network->sums[g->d[edge]] += g->w[edge];
    }
    for (unsigned cell = 0; cell < g->nc; ++cell)
        network->state[cell] = network->sums[cell] > g->t[cell];
    return 0;
}
typedef struct {forward_network n;uint8_t in[8];unsigned q[32],draw[32],action[4],explore;} explore256;
static explore256 ex256;
static void ex_ticks256(unsigned advance){
 for(unsigned t=0;t<32;t++){ex256.in[7]=advance&&t==0;if(rbla04c_tick(&ex256.n,ex256.in))nc207_fail("exploration tick");}
}

static void support_init256(void){
 nc207_builder b={0};
 memset(&b,0,sizeof b);unsigned pulse[16];for(unsigned i=0;i<16;i++)pulse[i]=na208_copy(&b,i?pulse[i-1]:0x80000000U+7);
 for(unsigned j=0;j<32;j++)ex256.q[j]=nc207_node(&b,0);
 unsigned x1[32],x2[32],x3[32];
 for(unsigned j=0;j<32;j++)x1[j]=j>=13?na208_xor(&b,ex256.q[j],ex256.q[j-13]):na208_copy(&b,ex256.q[j]);
 for(unsigned j=0;j<32;j++)x2[j]=j+17<32?na208_xor(&b,x1[j],x1[j+17]):na208_copy(&b,x1[j]);
 for(unsigned j=0;j<32;j++)x3[j]=j>=5?na208_xor(&b,x2[j],x2[j-5]):na208_copy(&b,x2[j]);
 for(unsigned j=0;j<32;j++){ex256.draw[j]=na208_reg(&b,x3[j],pulse[7]);na208_store(&b,ex256.q[j],ex256.draw[j],pulse[11]);}
 ex256.explore=nc207_node(&b,-1);for(unsigned j=2;j<6;j++)nc207_edge(&b,ex256.draw[j],ex256.explore,-1);nc207_edge(&b,0x80000000U+4,ex256.explore,-1);nc207_edge(&b,0x80000000U+5,ex256.explore,-1);
 unsigned off=na208_not(&b,ex256.explore);
 for(unsigned a=0;a<4;a++){
  unsigned match=nc207_node(&b,((a&1)!=0)+((a&2)!=0)-1);
  for(unsigned j=0;j<2;j++)nc207_edge(&b,ex256.draw[j],match,(a>>j)&1?1:-1);
  ex256.action[a]=na208_or(&b,na208_and(&b,match,ex256.explore),na208_and(&b,off,0x80000000U+a));
 }
 finish256(&b,&ex256.n,8);for(unsigned j=0;j<32;j++)ex256.n.state[ex256.q[j]]=(256169001u>>j)&1;ex_ticks256(0);
}
static uint32_t explore_rng256(void){uint32_t v=0;for(unsigned j=0;j<32;j++)v|=(uint32_t)ex256.n.state[ex256.q[j]]<<j;return v;}

#define WORKBENCH_LOCAL_CELLS 5
enum { LOCAL_CELLS=5, LOCAL_SOURCES=6, LOCAL_TICKS=6, LOCAL_MAX_DRAFTS=4096 };
typedef unsigned long long local_code;
typedef struct {
    local_code code;
    unsigned forecast, distance;
#ifdef WORKBENCH_STATE_DISTINCTIONS
    unsigned aliases;
#endif
#ifdef WORKBENCH_EDIT_PLATEAU
    unsigned changed_wires;
#endif
} local_trial;
typedef struct { local_code *slots; unsigned mask; } local_seen;

static unsigned local_code_bucket(const local_seen *seen, local_code code) {
    unsigned bucket = (code * UINT32_C(2654435761)) & seen->mask;
    while (seen->slots[bucket] && seen->slots[bucket] != code + 1)
        bucket = (bucket + 1) & seen->mask;
    return bucket;
}
static int local_remember(local_seen *seen, local_code code) {
    unsigned bucket = local_code_bucket(seen, code);
    if (seen->slots[bucket]) return 0;
    seen->slots[bucket] = code + 1;
    return 1;
}
static local_code local_draw(local_code universe) {
#if WORKBENCH_LOCAL_CELLS > 4
    local_code draw, limit = UINT64_MAX - (UINT64_MAX % universe);
    do {
        ex_ticks256(1);
        draw = (local_code)explore_rng256() << 32;
        ex_ticks256(1);
        draw |= explore_rng256();
    } while (draw >= limit);
    return draw % universe;
#elif WORKBENCH_LOCAL_CELLS > 3
    uint32_t draw, limit = UINT32_MAX - (UINT32_MAX % universe);
    do {
        ex_ticks256(1);
        draw = explore_rng256();
    } while (draw > limit);
    return (draw - 1) % universe;
#else
    ex_ticks256(1);
    return explore_rng256() % universe;
#endif
}
static local_trial local_sample(local_code universe, local_seen *seen) {
    local_code code;
    do {
        code = local_draw(universe);
    } while (!local_remember(seen, code));
    return (local_trial){.code=code};
}
static int local_sample_practice(unsigned seed, unsigned count) {
    if (!seed || !count || count > LOCAL_MAX_DRAFTS) return 2;
    const unsigned wires = LOCAL_CELLS * LOCAL_SOURCES;
    local_code universe = 1;
    unsigned capacity = 2;
    for (unsigned slot = 0; slot < wires; ++slot) universe *= 3;
    if (count > universe) return 2;
    while (capacity < 2 * count) capacity *= 2;
    local_seen seen = {calloc(capacity, sizeof(local_code)), capacity - 1};
    if (!seen.slots) nc207_fail("allocating practice circuit identities");
    support_init256();
    for (unsigned bit = 0; bit < 32; ++bit) ex256.n.state[ex256.q[bit]] = (seed >> bit) & 1u;
    const unsigned mask = (1u << LOCAL_TICKS) - 1;
    for (unsigned i = 0; i < count; ++i) {
        local_code code = local_sample(universe, &seen).code;
        ex_ticks256(1);
        unsigned first = explore_rng256() & mask, second;
        do {
            ex_ticks256(1);
            second = explore_rng256() & mask;
        } while (second == first);
        printf("{\"code\":%llu,\"inputs\":[%u,%u]}\n", code, first, second);
    }
    free(ex256.n.state); free(ex256.n.sums);
    free(ex256.n.graph.t); free(ex256.n.graph.w); free(ex256.n.graph.s); free(ex256.n.graph.d);

    free(seen.slots);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 4 || strcmp(argv[1], "--sample-practice") != 0) return 2;
    return local_sample_practice((unsigned)strtoul(argv[2], NULL, 10),
                                 (unsigned)strtoul(argv[3], NULL, 10));
}
