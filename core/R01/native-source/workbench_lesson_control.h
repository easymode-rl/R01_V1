/* Bounded cursors advance from acknowledged work. The current phase and
   the observed result determine the next lesson phase in the cells. */
#include "role21_0666.h"

enum { CURSOR_WIDTH=12, CURSOR_DONE=12 };
typedef struct {
    uint8_t state[13],limit[12];
} lesson_cursor;

static const int cr21_t[]={0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-1};
static const int cr21_e[]={0,14,1,13,14,1,14,0,-1,0,0,1,13,0,1,1,16,1,15,16,1,16,1,-1,1,1,1,15,1,1,2,18,1,17,18,1,18,2,-1,2,2,1,17,2,1,3,20,1,19,20,1,20,3,-1,3,3,1,19,3,1,4,22,1,21,22,1,22,4,-1,4,4,1,21,4,1,5,24,1,23,24,1,24,5,-1,5,5,1,23,5,1,6,26,1,25,26,1,26,6,-1,6,6,1,25,6,1,7,28,1,27,28,1,28,7,-1,7,7,1,27,7,1,8,30,1,29,30,1,30,8,-1,8,8,1,29,8,1,9,32,1,31,32,1,32,9,-1,9,9,1,31,9,1,10,34,1,33,34,1,34,10,-1,10,10,1,33,10,1,11,36,1,35,36,1,36,11,-1,11,11,1,35,11,1,0,38,-1,1,39,-1,2,40,-1,3,41,-1,4,42,-1,5,43,-1,6,44,-1,7,45,-1,8,46,-1,9,47,-1,10,48,-1,11,73,-1,-13,13,1,0,71,1,-1,71,-1,-1,72,1,0,72,-1,-13,15,1,38,15,-1,1,69,1,-2,69,-1,-2,70,1,1,70,-1,-13,17,1,38,17,-1,39,17,-1,2,67,1,-3,67,-1,-3,68,1,2,68,-1,-13,19,1,38,19,-1,39,19,-1,40,19,-1,3,65,1,-4,65,-1,-4,66,1,3,66,-1,-13,21,1,38,21,-1,39,21,-1,40,21,-1,41,21,-1,4,63,1,-5,63,-1,-5,64,1,4,64,-1,-13,23,1,38,23,-1,39,23,-1,40,23,-1,41,23,-1,42,23,-1,5,61,1,-6,61,-1,-6,62,1,5,62,-1,-13,25,1,38,25,-1,39,25,-1,40,25,-1,41,25,-1,42,25,-1,43,25,-1,6,59,1,-7,59,-1,-7,60,1,6,60,-1,-13,27,1,38,27,-1,39,27,-1,40,27,-1,41,27,-1,42,27,-1,43,27,-1,44,27,-1,7,57,1,-8,57,-1,-8,58,1,7,58,-1,-13,29,1,38,29,-1,39,29,-1,40,29,-1,41,29,-1,42,29,-1,43,29,-1,44,29,-1,45,29,-1,8,55,1,-9,55,-1,-9,56,1,8,56,-1,-13,31,1,38,31,-1,39,31,-1,40,31,-1,41,31,-1,42,31,-1,43,31,-1,44,31,-1,45,31,-1,46,31,-1,9,53,1,-10,53,-1,-10,54,1,9,54,-1,-13,33,1,38,33,-1,39,33,-1,40,33,-1,41,33,-1,42,33,-1,43,33,-1,44,33,-1,45,33,-1,46,33,-1,47,33,-1,10,51,1,-11,51,-1,-11,52,1,10,52,-1,-13,35,1,38,35,-1,39,35,-1,40,35,-1,41,35,-1,42,35,-1,43,35,-1,44,35,-1,45,35,-1,46,35,-1,47,35,-1,48,35,-1,11,49,1,-12,49,-1,-12,50,1,11,50,-1,-13,37,1,71,37,-1,72,37,-1,69,37,-1,70,37,-1,67,37,-1,68,37,-1,65,37,-1,66,37,-1,63,37,-1,64,37,-1,61,37,-1,62,37,-1,59,37,-1,60,37,-1,57,37,-1,58,37,-1,55,37,-1,56,37,-1,53,37,-1,54,37,-1,51,37,-1,52,37,-1,49,37,-1,50,37,-1,12,12,1,37,12,1};
static const int cr21_taps[]={0,1,2,3,4,5,6,7,8,9,10,11,12};
/* The checked workbench reads the same signed CSR rows as the bridge. */
static void lesson_cursor_layer(uint8_t *out,const uint8_t *in,unsigned size,
                                const int *cut,const size_t *offset,
                                const unsigned *source,const int *weight) {
    for(unsigned j=0;j<size;j++) {
        int total=0;
        for(size_t k=offset[j];k<offset[j+1];k++) {
            total+=in[source[k]]*weight[k];
        }
        out[j]=total>cut[j];
    }
}

static void lesson_cursor_init(lesson_cursor *cursor) {
    memset(cursor,0,sizeof *cursor);
}

static void lesson_cursor_limit(lesson_cursor *cursor,unsigned count) {
    if(!count || count>(1u<<CURSOR_WIDTH)) nc207_fail("invalid lesson count");
    for(unsigned j=0;j<CURSOR_WIDTH;j++) cursor->limit[j]=((count-1)>>j)&1u;
}

static void lesson_cursor_start(lesson_cursor *cursor,unsigned count) {
    memset(cursor->state,0,sizeof cursor->state);
    lesson_cursor_limit(cursor,count);
}

static unsigned lesson_cursor_index(const lesson_cursor *cursor) {
    unsigned index=0;
    for(unsigned j=0;j<CURSOR_WIDTH;j++) index|=(unsigned)cursor->state[j]<<j;
    return index;
}

static void lesson_cursor_next(lesson_cursor *cursor) {
    uint8_t frame[25],commit[50];
    memcpy(frame,cursor->state,13);
    memcpy(frame+13,cursor->limit,12);
    memcpy(commit,frame,13);
    lesson_cursor_layer(commit+13,frame,ROLE21_FEATURES,r21_features_t,
                         r21_features_off,r21_features_src,r21_features_w);
    lesson_cursor_layer(cursor->state,commit,13,r21_commit_t,
                         r21_commit_off,r21_commit_src,r21_commit_w);
}

enum lesson_phase {
    LESSON_REFRESH, LESSON_EXTEND, LESSON_PUBLISH, LESSON_REVIEW,
    LESSON_GUIDED, LESSON_RANDOM, LESSON_REFINE,
    LESSON_FINISHED, LESSON_LIMITED, LESSON_PHASES
};
enum { LESSON_OK, LESSON_CONTRADICTION, LESSON_BLOCKED, LESSON_CLOSED,
       LESSON_GUIDED_MODE, LESSON_RANDOM_MODE, LESSON_ADVANCE, LESSON_PORTS };

typedef struct {
    rbla04c_network network;
    unsigned phase[LESSON_PHASES];
    uint8_t input[LESSON_PORTS];
} lesson_control;

static void lesson_route(nc207_builder *graph,unsigned phase,unsigned event,unsigned mode,unsigned dest) {
    unsigned ready=nc207_node(graph,mode<LESSON_PORTS?2:1);
    nc207_edge(graph,phase,ready,1);
    nc207_edge(graph,model_port(event),ready,1);
    if (mode<LESSON_PORTS) nc207_edge(graph,model_port(mode),ready,1);
    nc207_edge(graph,ready,dest,1);
}

static const int p22_t[]={0,0,0,0,0,0,0,0,0,1,1,1,1,1,1,1,1,1,1,1,1,1,2,1,2,1,1,2,1};
static const int p22_w[]={0,0,1,9,0,1,-7,0,-1,1,1,1,10,1,1,-7,1,-1,2,2,1,11,2,1,-7,2,-1,3,3,1,12,3,1,-7,3,-1,4,4,1,13,4,1,-7,4,-1,5,5,1,14,5,1,-7,5,-1,6,6,1,15,6,1,-7,6,-1,7,7,1,16,7,1,-7,7,-1,8,8,1,17,8,1,-7,8,-1,-1,19,1,0,19,1,-1,20,1,1,20,1,-1,21,1,2,21,1,-1,23,1,4,23,1,-1,26,1,5,26,1,-1,18,1,6,18,1,3,27,1,-1,27,1,-4,27,1,3,22,1,-1,22,1,-5,22,1,3,24,1,-1,24,1,-6,24,1,-2,25,1,3,25,1,4,25,1,5,25,1,-3,28,1,0,28,1,1,28,1,2,28,1,3,28,1,4,28,1,5,28,1,6,28,1,-7,9,1,18,9,1,-7,10,1,19,10,1,-7,11,1,20,11,1,-7,12,1,21,12,1,-7,13,1,22,13,1,-7,14,1,23,14,1,24,14,1,-7,15,1,25,15,1,-7,16,1,26,16,1,27,16,1,-7,17,1,28,17,1};
static const int p22_o[]={0,1,2,3,4,5,6,7,8};
static void lesson_control_init(lesson_control *c,unsigned mode){
nc207_builder g={0};for(unsigned i=0;i<sizeof(p22_t)/sizeof(*p22_t);++i)nc207_node(&g,p22_t[i]);
for(unsigned i=0;i<sizeof(p22_w)/sizeof(*p22_w);i+=3){int s=p22_w[i];nc207_edge(&g,s<0?model_port(-1-s):(unsigned)s,p22_w[i+1],p22_w[i+2]);}
for(unsigned j=0;j<LESSON_PHASES;j++)c->phase[j]=p22_o[j];finish256(&g,&c->network,LESSON_PORTS);
c->input[LESSON_CLOSED+mode]=1;c->network.state[c->phase[LESSON_REFRESH]]=1;
}
static unsigned lesson_current(const lesson_control *control) {
    for (unsigned phase=0;phase<LESSON_PHASES;++phase)
        if (control->network.state[control->phase[phase]]) return phase;
    nc207_fail("recurrent lesson emitted no phase");
    return LESSON_LIMITED;
}

static void lesson_event(lesson_control *control,unsigned event) {
    control->input[event]=1;
    for (unsigned i=0;i<2;++i)
        if (rbla04c_tick(&control->network,control->input)) nc207_fail("reading lesson event");
    control->input[LESSON_ADVANCE]=1;
    if (rbla04c_tick(&control->network,control->input)) nc207_fail("dispatching lesson phase");
    control->input[LESSON_ADVANCE]=0;
    control->input[event]=0;
    if (rbla04c_tick(&control->network,control->input)) nc207_fail("latching lesson phase");
}

static int verify_lesson_control(void) {
    lesson_cursor cursor={0};
    lesson_cursor_init(&cursor);
    lesson_cursor_start(&cursor,2);
    for (unsigned i=0;i<3600;++i) {
        if (cursor.state[CURSOR_DONE] || lesson_cursor_index(&cursor)!=i)
            nc207_fail("lesson cursor missed an address");
        if (i==1) lesson_cursor_limit(&cursor,3600);
        lesson_cursor_next(&cursor);
    }
    if (!cursor.state[CURSOR_DONE]) nc207_fail("lesson cursor failed to stop");
    for (unsigned mode=0;mode<3;++mode) {
        lesson_control control={0};
        lesson_control_init(&control,mode);
        const unsigned path[]={LESSON_REFRESH,LESSON_EXTEND,LESSON_PUBLISH,LESSON_REVIEW};
        for (unsigned i=0;i<sizeof path/sizeof *path;++i) {
            if (lesson_current(&control)!=path[i]) nc207_fail("wrong recurrent lesson phase");
            lesson_event(&control,LESSON_OK);
        }
        unsigned selected=mode==0?LESSON_FINISHED:(mode==1?LESSON_GUIDED:LESSON_RANDOM);
        if (lesson_current(&control)!=selected) nc207_fail("wrong recurrent evidence strategy");
        if (mode) {
            lesson_event(&control,LESSON_CONTRADICTION);
            if (lesson_current(&control)!=LESSON_REFINE) nc207_fail("contradiction did not trigger refinement");
            lesson_event(&control,LESSON_OK);
            if (lesson_current(&control)!=LESSON_REFRESH) nc207_fail("revision did not restart lesson");
            lesson_event(&control,LESSON_BLOCKED);
            if (lesson_current(&control)!=LESSON_LIMITED) nc207_fail("exhausted lesson did not stop");
        }
        rbla04c_destroy(&control.network);
    }
    puts("recurrent lesson control verified");
    return 0;
}
