/* Copy-only adapter. All decision rails come from the installed sparse executor. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>
#define API __declspec(dllexport)
typedef uint8_t bit;
typedef struct {
    size_t cells, inputs;
    const int *threshold;
    const size_t *ro;
    const unsigned *rs;
    const int *rw;
    const size_t *io;
    const unsigned *is;
    const int *iw;
} Graph;
typedef int (*Executor)(size_t,size_t,size_t,const int*,const size_t*,const unsigned*,
                        const int*,const size_t*,const unsigned*,const int*,const bit*,const bit*,bit*);
enum {NOISE,MOTOR,COMPARE,BALLOT,RESTLESS,CURSOR,GRAPH_COUNT};
static Graph graph[GRAPH_COUNT];
static Executor execute;
static bit state[GRAPH_COUNT][80], trace[64*62];
static int ballot_tap[4],rest_tap[4],ballot_token,rest_token;
API void bind_graphs(Executor fn,const Graph *g,const int *a,const int *b,int at,int bt){
    execute=fn;memcpy(graph,g,sizeof(graph));memcpy(ballot_tap,a,4*sizeof(int));
    memcpy(rest_tap,b,4*sizeof(int));ballot_token=at;rest_token=bt;
}
static void run(int id,const bit *frames,size_t ticks){
    Graph g=graph[id];
    if(g.cells>80 || ticks*g.cells>sizeof(trace)) abort();
    if(execute(g.cells,g.inputs,ticks,g.threshold,g.ro,g.rs,g.rw,g.io,g.is,g.iw,state[id],frames,trace)) abort();
    memcpy(state[id],trace+(ticks-1)*g.cells,g.cells);
}
#include "../../../../native-source/role21_0666.h"
/* The stock bridge retains its public scan ABI and Role 23 restart contract. */
typedef int (*Role21Step)(size_t,size_t,const int*,const size_t*,const unsigned*,
                          const int*,const size_t*,const unsigned*,const int*,
                          const bit*,const bit*,bit*);
static Role21Step role21_step;
static bit role21_limit[12];
static uint64_t role21_calls;

API void role21_bind_0667(Role21Step fn){ role21_step=fn; }
API uint64_t role21_advances_0667(void){ return role21_calls; }

static void role21_set_limit(unsigned count){
    if(!count || count>4096) abort();
    for(unsigned j=0;j<12;j++) role21_limit[j]=((count-1)>>j)&1u;
}

static void role21_advance(void){
    const bit zero[ROLE21_FEATURES]={0};
    bit frame[25],commit[50],out[13];
    bit *q=state[CURSOR];
    memcpy(frame,q,13);
    memcpy(frame+13,role21_limit,12);
    memcpy(commit,q,13);
    if(!role21_step ||
       role21_step(ROLE21_FEATURES,25,r21_features_t,r21_features_zero,NULL,NULL,
                   r21_features_off,r21_features_src,r21_features_w,zero,frame,commit+13) ||
       role21_step(13,50,r21_commit_t,r21_commit_zero,NULL,NULL,
                   r21_commit_off,r21_commit_src,r21_commit_w,zero,commit,out)) abort();
    memcpy(q,out,13);
    ++role21_calls;
}

static void role21_begin(unsigned count){
    memset(state[CURSOR],0,sizeof(state[CURSOR]));
    role21_set_limit(count);
}

static void cursor(int reset){
    if(reset) role21_begin(50);
    else {
        role21_set_limit(50);
        role21_advance();
    }
}
API void start(uint32_t seed){
    memset(state,0,sizeof(state));
    for(int j=0;j<31;j++)state[NOISE][j]=(seed>>j)&1;
    state[BALLOT][ballot_token]=1;state[RESTLESS][rest_token]=1;cursor(1);
}
API unsigned motor_word(void){
    bit idle[62]={0},frame[2][39];
    run(NOISE,idle,62);
    for(int j=0;j<13;j++){
        frame[0][3*j]=0;frame[0][3*j+1]=state[NOISE][j];frame[0][3*j+2]=1;
    }
    memcpy(frame[1],frame[0],39);run(MOTOR,frame[0],2);
    unsigned word=0;for(int j=0;j<13;j++)word|=(unsigned)state[MOTOR][3*j+2]<<j;
    return word;
}
/* Feed legal unary frames to the actual Role 12 comparator cell. A base-16
   digit is doubled to leave room for the previous strict-greater rail. */
typedef unsigned (*Role12_0662)(void *,const void *,const void *,
                                          const unsigned *,unsigned,unsigned);
static Role12_0662 role12_0662;
static void *role12_step;
static const void *role12_nets,*role12_chains;
static const unsigned *role12_taps;
static uint64_t role12_votes;
API void role12_bind_0662(Role12_0662 vote,void *step,const void *nets,
                          const void *chains,const unsigned *taps){
    role12_0662=vote; role12_step=step; role12_nets=nets;
    role12_chains=chains; role12_taps=taps;
}
API uint64_t role12_votes_0662(void){return role12_votes;}
API int higher(unsigned challenger,unsigned incumbent){
    if(!role12_0662)abort();
    unsigned out=role12_0662(role12_step,role12_nets,role12_chains,role12_taps,challenger,incumbent);
    if(out>1)abort();
    role12_votes++;
    return (int)out;
}

static int read_onehot(int id,const int *tap){
    int selected=-1;
    for(int j=0;j<4;j++)if(state[id][tap[j]]){
        if(selected!=-1)abort();
        selected=j;
    }
    if(selected<0)abort();
    return selected;
}
/* Action codes 0..2 = accept an edit, 3 = hold, 4..6 = use a restart address. */
API int route(int mask){
    bit votes[2][3],decision[2][4]={0};
    for(int j=0;j<3;j++)votes[0][j]=votes[1][j]=(mask>>j)&1;
    run(BALLOT,votes[0],2);
    int which=read_onehot(BALLOT,ballot_tap);
    decision[0][which]=decision[1][which]=1;
    run(RESTLESS,decision[0],2);
    int selected=read_onehot(RESTLESS,rest_tap);
    if(which!=3){cursor(1);return selected;}
    cursor(0);
    if(!state[CURSOR][12])return 3;
    cursor(1);return 4+selected;
}
API void restart_clock(void){cursor(1);}

