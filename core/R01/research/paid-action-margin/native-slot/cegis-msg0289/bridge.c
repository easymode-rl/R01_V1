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
static void cursor(int reset){
    /* Live Role 21 startup and advance contract. Limit 50 ballots = 150 proposals. */
    bit frames[6][13]={0};
    for(int t=0;t<6;t++)for(int j=0;j<12;j++)frames[t][j]=(49u>>j)&1;
    if(reset){memset(state[CURSOR],0,80);run(CURSOR,frames[0],4);}
    else {frames[0][12]=1;run(CURSOR,frames[0],6);}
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
API int higher(unsigned challenger,unsigned incumbent){
    bit greater=0;
    do{
        unsigned a=2*(challenger&15)+greater,b=2*(incumbent&15);
        bit frame[96]={0};
        for(unsigned j=0;j<32;j++){frame[2*j]=(j<a);frame[64+j]=(j>=b);}
        run(COMPARE,frame,1);greater=state[COMPARE][0];
        challenger>>=4;incumbent>>=4;
    }while(challenger||incumbent);
    return greater;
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

