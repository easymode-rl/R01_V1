/* Construct a state machine from reset-and-observe queries. The referee
   never names states, shares reference wiring, or supplies counterexamples.
   The host queues raw observations. Recurrent cells compare the histories
   used for state formation, and the proposed circuit is a recurrent graph. */
enum { BUILDER_STATES=32, BUILDER_TICKS=60, BUILDER_CACHE=1<<18 };
#ifdef WORKBENCH_STATE_BANK
#include "workbench_state_bank.h"
#endif
#ifdef WORKBENCH_NATIVE_AGENDA
#include "workbench_question_agenda.h"
#endif
#ifdef WORKBENCH_TRANSITION_MEMORY
#include "workbench_transition_memory.h"
#endif
typedef struct { uint64_t bits; unsigned ticks; } builder_word;
static uint64_t builder_mask(unsigned ticks) {
    return (UINT64_C(1)<<ticks)-1;
}

#ifdef WORKBENCH_STATE_LEARNING
#include "workbench_signature.h"
#endif

#ifdef WORKBENCH_HISTORY_WORDS
#include "workbench_history_words.h"
#endif
#ifdef WORKBENCH_LESSON_CONTROL
#include "workbench_lesson_control.h"
#include "workbench_random_address.h"
#endif

enum { ACCESS_WORD, CONTINUATION_WORD };
typedef struct {
    builder_word input;
    unsigned result,valid;
#ifdef WORKBENCH_NATIVE_FORECAST
    unsigned checked_stage,mismatch;
#endif
} builder_receipt;
typedef struct {
#ifdef WORKBENCH_HISTORY_WORDS
    history_words words;
#else
    builder_word words[2][BUILDER_STATES];
#endif
    unsigned states,tests,queries,budget,sweeps,random_tests;
#ifdef WORKBENCH_TRANSITION_MEMORY
    transition_memory transitions[2];
    unsigned published;
#else
    unsigned next[BUILDER_STATES][2],level[BUILDER_STATES];
#endif
    builder_receipt *cache;
    builder_word *probed;
#ifdef WORKBENCH_STATE_BANK
    state_bank bank;
    unsigned completed_tests;
#else
    uint32_t rows[BUILDER_STATES];
    rbla04c_network compare;
    unsigned different;
#endif
#ifdef WORKBENCH_NATIVE_FORECAST
    rbla04c_network evidence;
    unsigned contradiction;
#ifndef WORKBENCH_TRANSITION_MEMORY
    rbla04c_network forecast;
    unsigned forecast_output,forecast_index[STATE_BANK_INDEX_BITS];
#endif
#endif
#ifdef WORKBENCH_NATIVE_AGENDA
    question_agenda agenda;
#endif
#ifdef WORKBENCH_STATE_LEARNING
    signature_collector signature;
#endif
#ifdef WORKBENCH_LESSON_CONTROL
    lesson_cursor scan,prefix;
    random_address address;
#endif
} state_builder;

static builder_word builder_read_word(const state_builder *builder,unsigned kind,unsigned index) {
#ifdef WORKBENCH_HISTORY_WORDS
    const history_words *words=&builder->words;
    return history_read(&words->memory,words->stored[kind*BUILDER_STATES+index]);
#else
    return builder->words[kind][index];
#endif
}

static void builder_write_word(state_builder *builder,unsigned kind,unsigned index,builder_word word) {
#ifdef WORKBENCH_HISTORY_WORDS
    history_store(&builder->words,kind*BUILDER_STATES+index,word);
#else
    builder->words[kind][index]=word;
#endif
}

static builder_word builder_join(state_builder *builder,builder_word a,builder_word b) {
#ifdef WORKBENCH_HISTORY_WORDS
    return history_join(&builder->words,a,b);
#else
    return (builder_word){a.bits|(b.bits<<a.ticks),a.ticks+b.ticks};
#endif
}

static builder_word builder_bit(unsigned bit) {
    return (builder_word){bit,1};
}

#ifdef WORKBENCH_NATIVE_REFINEMENT
#include "workbench_refinement.h"
#endif

#ifndef WORKBENCH_STATE_BANK
static void builder_init_compare(state_builder *b) {
    nc207_builder net={0};
    b->different=nc207_node(&net,0);
    for (unsigned i=0;i<BUILDER_STATES;++i)
        nc207_edge(&net,na208_xor(&net,model_port(i),model_port(BUILDER_STATES+i)),b->different,1);
    finish256(&net,&b->compare,2*BUILDER_STATES);
}

static int builder_equal(state_builder *b,uint32_t first,uint32_t second) {
    uint8_t input[2*BUILDER_STATES];
    for (unsigned i=0;i<BUILDER_STATES;++i) {
        input[i]=(first>>i)&1u;
        input[BUILDER_STATES+i]=(second>>i)&1u;
    }
    for (unsigned tick=0;tick<5;++tick)
        if (rbla04c_tick(&b->compare,input)) nc207_fail("comparing observed histories");
    return !b->compare.state[b->different];
}
#endif

static builder_receipt *builder_lookup(state_builder *b,builder_word word) {
    unsigned k=((word.bits^(word.bits>>31))*UINT64_C(11400714819323198485)+word.ticks)&(BUILDER_CACHE-1);
    while (b->cache[k].valid &&
           (b->cache[k].input.bits!=word.bits || b->cache[k].input.ticks!=word.ticks))
        k=(k+1)&(BUILDER_CACHE-1);
    return &b->cache[k];
}

static int builder_measure(state_builder *b,builder_word word,unsigned *result) {
    if (!word.ticks) { *result=0; return 1; }
    if (word.ticks>BUILDER_TICKS) return 0;
    builder_receipt *saved=builder_lookup(b,word);
    if (saved->valid) { *result=saved->result; return 1; }
    if (b->queries==b->budget) return 0;
    printf("{\"event\":\"query\",\"input\":%llu,\"ticks\":%u}\n",
           (unsigned long long)word.bits,word.ticks);
    fflush(stdout);
    char line[96],tail;
    unsigned long long trace;
    if (!fgets(line,sizeof line,stdin) || sscanf(line,"R %llu %c",&trace,&tail)!=1 ||
        trace>builder_mask(word.ticks)) nc207_fail("invalid measured observation");
    b->probed[b->queries++]=word;
    for (unsigned ticks=1;ticks<=word.ticks;++ticks) {
        builder_word prefix={word.bits&builder_mask(ticks),ticks};
        builder_receipt *slot=builder_lookup(b,prefix);
        unsigned value=(trace>>(ticks-1))&1u;
        if (slot->valid && slot->result!=value) nc207_fail("contradictory measured observation");
        if (!slot->valid) *slot=(builder_receipt){.input=prefix,.result=value,.valid=1};
    }
    *result=(trace>>(word.ticks-1))&1u;
    return 1;
}

static int builder_signature(state_builder *b,builder_word access,uint32_t *row) {
#ifdef WORKBENCH_STATE_LEARNING
    signature_collector *collector=&b->signature;
    signature_start(collector,b->tests);
    while (!collector->network.state[collector->complete]) {
        unsigned observed;
        builder_word suffix=builder_read_word(b,CONTINUATION_WORD,signature_position(collector));
        if (!builder_measure(b,builder_join(b,access,suffix),&observed)) return 0;
        signature_observe(collector,observed);
    }
    *row=signature_read(collector);
#else
    *row=0;
    for (unsigned i=0;i<b->tests;++i) {
        unsigned result;
        builder_word suffix=builder_read_word(b,CONTINUATION_WORD,i);
        if (!builder_measure(b,builder_join(b,access,suffix),&result)) return 0;
        *row|=(uint32_t)result<<i;
    }
#endif
    return 1;
}

static int builder_refresh_row(state_builder *b,unsigned i) {
    uint32_t row;
    if (!builder_signature(b,builder_read_word(b,ACCESS_WORD,i),&row)) return 0;
#ifndef WORKBENCH_TRANSITION_MEMORY
    b->level[i]=row&1u;
#endif
#ifdef WORKBENCH_STATE_BANK
    state_bank_store(&b->bank,i,row);
#else
    b->rows[i]=row;
#endif
    return 1;
}

static int builder_extend_row(state_builder *b,unsigned i,unsigned bit) {
    builder_word access=builder_read_word(b,ACCESS_WORD,i);
    builder_word longer=builder_join(b,access,builder_bit(bit));
    uint32_t row;
    if (!builder_signature(b,longer,&row)) return 0;
#ifdef WORKBENCH_STATE_LEARNING
    state_assignment assigned=state_bank_assign(&b->bank,row);
    if (!assigned.possible) return 0;
    unsigned pair=assigned.index;
    if (assigned.created) {
        if (pair!=b->states) nc207_fail("recurrent state and history addresses diverged");
        builder_write_word(b,ACCESS_WORD,b->states++,longer);
    }
#else
#ifdef WORKBENCH_STATE_BANK
    unsigned pair=state_bank_find(&b->bank,row);
    if (pair==BUILDER_STATES) pair=b->states;
#else
    unsigned pair=0;
    while (pair<b->states && !builder_equal(b,b->rows[pair],row)) ++pair;
#endif
    if (pair==b->states) {
        if (b->states==BUILDER_STATES) return 0;
#ifndef WORKBENCH_TRANSITION_MEMORY
        b->level[pair]=row&1u;
#endif
#ifdef WORKBENCH_STATE_BANK
        state_bank_store(&b->bank,pair,row);
#else
        b->rows[pair]=row;
#endif
        builder_write_word(b,ACCESS_WORD,b->states++,longer);
    }
#endif
#ifdef WORKBENCH_TRANSITION_MEMORY
    transition_store(&b->transitions[b->published^1u],i,bit,pair,row&1u);
#else
    b->next[i][bit]=pair;
#endif
    return 1;
}

#ifdef WORKBENCH_LESSON_CONTROL
static int builder_refresh(state_builder *b) {
    lesson_cursor_start(&b->scan,b->states);
    while (!b->scan.state[CURSOR_DONE]) {
        if (!builder_refresh_row(b,lesson_cursor_index(&b->scan))) return 0;
        lesson_cursor_next(&b->scan);
    }
    return 1;
}

static int builder_extend(state_builder *b) {
    lesson_cursor_start(&b->scan,2*b->states);
    while (!b->scan.state[CURSOR_DONE]) {
        unsigned position=lesson_cursor_index(&b->scan),before=b->states;
        if (!builder_extend_row(b,position>>1,position&1u)) return 0;
        if (b->states!=before) lesson_cursor_limit(&b->scan,2*b->states);
        lesson_cursor_next(&b->scan);
    }
    return 1;
}
#else
static int builder_close_table(state_builder *b) {
    for (unsigned i=0;i<b->states;++i)
        if (!builder_refresh_row(b,i)) return 0;
    for (unsigned i=0;i<b->states;++i)
        for (unsigned bit=0;bit<2;++bit)
            if (!builder_extend_row(b,i,bit)) return 0;
    return 1;
}
#endif

#ifdef WORKBENCH_NATIVE_FORECAST
static nc207_builder builder_layout(const state_builder *b);
#include "workbench_native_forecast.h"
#else
static unsigned builder_predict(const state_builder *b,builder_word word) {
    unsigned state=0;
    for (unsigned i=0;i<word.ticks;++i) state=b->next[state][(word.bits>>i)&1u];
    return state;
}
#endif

static int builder_try(state_builder *b,builder_word query,builder_word *mistake) {
    unsigned actual;
    if (!builder_measure(b,query,&actual)) return -1;
#ifdef WORKBENCH_NATIVE_FORECAST
    if (!builder_forecast_mismatch(b,query,actual)) return 0;
#else
    if (actual==b->level[builder_predict(b,query)]) return 0;
#endif
    *mistake=query;
    return 1;
}

#ifdef WORKBENCH_LESSON_CONTROL
static int builder_review(state_builder *b,builder_word *mistake) {
    if (!b->queries) return 0;
    lesson_cursor_start(&b->scan,b->queries);
    while (!b->scan.state[CURSOR_DONE]) {
        builder_word query=b->probed[lesson_cursor_index(&b->scan)];
        lesson_cursor_start(&b->prefix,query.ticks);
        while (!b->prefix.state[CURSOR_DONE]) {
            unsigned length=lesson_cursor_index(&b->prefix)+1;
            int result=builder_try(b,(builder_word){query.bits&builder_mask(length),length},mistake);
            if (result) return result;
            lesson_cursor_next(&b->prefix);
        }
        lesson_cursor_next(&b->scan);
    }
    return 0;
}
#else
static int builder_review(state_builder *b,builder_word *mistake) {
    for (unsigned i=0;i<b->queries;++i) {
        builder_word query=b->probed[i];
        for (unsigned n=1;n<=query.ticks;++n) {
            int result=builder_try(b,(builder_word){query.bits&builder_mask(n),n},mistake);
            if (result) return result;
        }
    }
    return 0;
}
#endif

static int builder_guided(state_builder *b,builder_word *mistake) {
#ifdef WORKBENCH_NATIVE_AGENDA
    question_agenda *agenda=&b->agenda;
    agenda_start(agenda,b->states,b->tests);
    while (!agenda->network.state[agenda->done]) {
        unsigned state=agenda_read(agenda,AGENDA_ACCESS);
        unsigned test=agenda_read(agenda,AGENDA_CONT);
        builder_word middle={agenda_read(agenda,AGENDA_BITS),agenda_read(agenda,AGENDA_LENGTH)+1};
        builder_word prefix=builder_read_word(b,ACCESS_WORD,state);
        builder_word suffix=builder_read_word(b,CONTINUATION_WORD,test);
        builder_word query=builder_join(b,builder_join(b,prefix,middle),suffix);
        int result=builder_try(b,query,mistake);
        if (result) return result;
        agenda_next(agenda);
    }
#else
    for (unsigned ticks=1;ticks<=3;++ticks)
        for (unsigned i=0;i<b->states;++i)
            for (unsigned bits=0;bits<(1u<<ticks);++bits)
                for (unsigned suffix=0;suffix<b->tests;++suffix) {
                    builder_word middle={bits,ticks};
                    builder_word prefix=builder_read_word(b,ACCESS_WORD,i);
                    builder_word tail=builder_read_word(b,CONTINUATION_WORD,suffix);
                    builder_word query=builder_join(b,builder_join(b,prefix,middle),tail);
                    int result=builder_try(b,query,mistake);
                    if (result) return result;
                }
#endif
    return 0;
}

static int builder_random(state_builder *b,unsigned guided,builder_word *mistake) {
#ifdef WORKBENCH_LESSON_CONTROL
    lesson_cursor_start(&b->scan,b->random_tests);
    while (!b->scan.state[CURSOR_DONE]) {
#else
    for (unsigned i=0;i<b->random_tests;++i) {
#endif
        ex_ticks256(1);
        unsigned draw=explore_rng256();
        builder_word query={draw&builder_mask(16),16};
        if (guided) {
#ifdef WORKBENCH_LESSON_CONTROL
            unsigned anchor=random_address_read(&b->address,draw>>16,b->states);
            query=builder_join(b,builder_read_word(b,ACCESS_WORD,anchor),query);
#else
            query=builder_join(b,builder_read_word(b,ACCESS_WORD,(draw>>16)%b->states),query);
#endif
        }
        int result=builder_try(b,query,mistake);
        if (result) return result;
#ifdef WORKBENCH_LESSON_CONTROL
        lesson_cursor_next(&b->scan);
#endif
    }
    return 0;
}

#ifndef WORKBENCH_LESSON_CONTROL
static int builder_find_disagreement(state_builder *b,unsigned mode,builder_word *mistake) {
    int result=builder_review(b,mistake);
    if (result || !mode) return result;
    if (mode==1) {
        result=builder_guided(b,mistake);
        if (result) return result;
    }
    return builder_random(b,mode==1,mistake);
}
#endif

static int builder_commit_distinction(state_builder *b,builder_word tail) {
    for (unsigned k=0;k<b->tests;++k) {
        builder_word old=builder_read_word(b,CONTINUATION_WORD,k);
        if (old.bits==tail.bits && old.ticks==tail.ticks)
            nc207_fail("known state distinction was contradicted");
    }
    builder_write_word(b,CONTINUATION_WORD,b->tests++,tail);
    return 1;
}

#ifdef WORKBENCH_NATIVE_REFINEMENT
static int builder_refine(state_builder *b,refinement_cursor *cut,builder_word mistake) {
    if (b->tests==BUILDER_STATES) return 0;
    unsigned observed;
    if (!builder_measure(b,mistake,&observed)) return 0;
    cut_load(cut,mistake,observed);
    builder_forecast_reset(b);
    while (cut->network.state[cut->request]) {
        builder_forecast_step(b,cut->network.state[cut->queue[0]]);
        unsigned access=builder_forecast_state(b);
        builder_word prefix=builder_read_word(b,ACCESS_WORD,access);
        if (!builder_measure(b,builder_join(b,prefix,cut_tail(cut)),&observed)) return 0;
        cut_record(cut,observed);
    }
    if (!cut->network.state[cut->accepted]) nc207_fail("measured mistake supplied no distinguishing suffix");
    return builder_commit_distinction(b,cut_tail(cut));
}
#else
static int builder_refine(state_builder *b,builder_word mistake) {
    if (b->tests==BUILDER_STATES) return 0;
    unsigned before;
    if (!builder_measure(b,mistake,&before)) return 0;
#ifdef WORKBENCH_NATIVE_FORECAST
    builder_forecast_reset(b);
#else
    unsigned state=0;
#endif
    /* Find a point where replacing the actual history by the currently
       assumed access history changes the outcome of the same continuation. */
    for (unsigned i=0;i<mistake.ticks;++i) {
        unsigned input=(mistake.bits>>i)&1u;
#ifdef WORKBENCH_NATIVE_FORECAST
        builder_forecast_step(b,input);
        unsigned state=builder_forecast_state(b);
#else
        state=b->next[state][input];
#endif
        builder_word tail={mistake.bits>>(i+1),mistake.ticks-i-1};
        unsigned after;
        if (!builder_measure(b,builder_join(b,builder_read_word(b,ACCESS_WORD,state),tail),&after)) return 0;
#ifdef WORKBENCH_NATIVE_FORECAST
        if (builder_outcomes_disagree(b,before,after)) {
#else
        if (before!=after) {
#endif
            return builder_commit_distinction(b,tail);
        }
        before=after;
    }
    nc207_fail("measured mistake supplied no distinguishing suffix");
    return 0;
}
#endif

#ifdef WORKBENCH_COMPACT_STATE_BUILDER
/* Two alternating banks carry the active state. In the first tick exactly
   one transition cell fires. The second tick stores its state and output. */
static nc207_builder builder_layout(const state_builder *b) {
    /* Previous state cells are exclusive. Transitions that share a
       destination and input condition may use a single threshold cell. */
    uint32_t routes[BUILDER_STATES][3]={{0}};
#ifdef WORKBENCH_TRANSITION_MEMORY
    unsigned level[BUILDER_STATES]={0};
    const transition_memory *memory=&b->transitions[b->published];
#else
    const unsigned *level=b->level;
#endif
    for (unsigned source=0;source<b->states;++source) {
#ifdef WORKBENCH_TRANSITION_MEMORY
        learned_transition off=transition_decode(memory,memory->row[2*source]);
        learned_transition on=transition_decode(memory,memory->row[2*source+1]);
        unsigned no=off.destination,yes=on.destination;
        level[no]=off.output;
        level[yes]=on.output;
#else
        unsigned no=b->next[source][0],yes=b->next[source][1];
#endif
        if (no==yes) routes[no][2]|=UINT32_C(1)<<source;
        else {
            routes[no][0]|=UINT32_C(1)<<source;
            routes[yes][1]|=UINT32_C(1)<<source;
        }
    }
    nc207_builder net={0};
    for (unsigned i=0;i<b->states;++i) nc207_node(&net,0);
    for (unsigned dest=0;dest<b->states;++dest)
        for (unsigned condition=0;condition<3;++condition)
            if (routes[dest][condition]) nc207_node(&net,condition==1);
    unsigned output=nc207_node(&net,0);
    nc207_edge(&net,model_port(1),0,1);
    unsigned gate=b->states;
    for (unsigned dest=0;dest<b->states;++dest) {
        for (unsigned condition=0;condition<3;++condition) {
            uint32_t from=routes[dest][condition];
            if (!from) continue;
            for (unsigned source=0;source<b->states;++source)
                if ((from>>source)&1u) nc207_edge(&net,source,gate,1);
            if (condition!=2) nc207_edge(&net,model_port(0),gate,condition?1:-1);
            nc207_edge(&net,gate,dest,1);
            if (level[dest]) nc207_edge(&net,gate,output,1);
            ++gate;
        }
    }
    return net;
}
#endif

static void builder_emit(const state_builder *b,const char *reason) {
#ifdef WORKBENCH_COMPACT_STATE_BUILDER
    nc207_builder net=builder_layout(b);
    unsigned tests=b->tests;
#ifdef WORKBENCH_STATE_BANK
    tests=b->completed_tests;
#endif
    printf("{\"event\":\"candidate\",\"reason\":\"%s\",\"states\":%u,\"cells\":%u,"
           "\"ticks_per_input\":2,\"queries\":%u,\"distinguishing_suffixes\":%u,\"thresholds\":[",
           reason,b->states,net.nc,b->queries,tests);
    for (unsigned i=0;i<net.nc;++i) printf("%s%d",i?",":"",net.t[i]);
    printf("],\"edges\":[");
    for (unsigned i=0;i<net.ne;++i) {
        unsigned source=net.s[i];
        if (source>=model_port(0)) source=net.nc+(source-model_port(0));
        printf("%s[%u,%u,%d]",i?",":"",source,net.d[i],net.w[i]);
    }
    nd213_freebuild(&net);
    putchar(']');
#ifdef WORKBENCH_NATIVE_FORECAST
    unsigned runtime_cells;
#ifdef WORKBENCH_TRANSITION_MEMORY
    runtime_cells=b->transitions[b->published].network.cells;
    printf(",\"recurrent_transition_memory\":true");
#else
    runtime_cells=b->forecast.cells;
#endif
    printf(",\"forecast_cells\":%u,\"comparison_cells\":%u,\"native_forecast\":true",
           runtime_cells,b->evidence.cells);
#endif
#ifdef WORKBENCH_NATIVE_REFINEMENT
    printf(",\"native_refinement\":true");
#endif
#ifdef WORKBENCH_NATIVE_AGENDA
    printf(",\"question_agenda_cells\":%u",b->agenda.network.cells);
#endif
#ifdef WORKBENCH_HISTORY_WORDS
    printf(",\"history_word_cells\":%u,\"question_composer_cells\":%u",
           b->words.memory.cells,b->words.composer.cells);
#endif
#ifdef WORKBENCH_STATE_LEARNING
    printf(",\"signature_collector_cells\":%u,\"recurrent_state_assignment\":true",
           b->signature.network.cells);
#endif
#ifdef WORKBENCH_LESSON_CONTROL
    printf(",\"recurrent_lesson_schedule\":true");
#endif
#ifdef WORKBENCH_STATE_BANK
    printf(",\"state_bank_cells\":%u,\"continuations\":[",(unsigned)b->bank.network.cells);
    for (unsigned i=1;i<b->completed_tests;++i) {
        builder_word suffix=builder_read_word(b,CONTINUATION_WORD,i);
        if (i>1) putchar(',');
        putchar('"');
        for (unsigned bit=0;bit<suffix.ticks;++bit)
            putchar('0'+((suffix.bits>>bit)&1u));
        putchar('"');
    }
    puts("]}");
#else
    puts("}");
#endif
#else
    unsigned cells=3*b->states+1, output=cells-1;
    printf("{\"event\":\"candidate\",\"reason\":\"%s\",\"states\":%u,\"cells\":%u,"
           "\"ticks_per_input\":2,\"queries\":%u,\"distinguishing_suffixes\":%u,\"thresholds\":[",
           reason,b->states,cells,b->queries,b->tests);
    for (unsigned i=0;i<cells;++i)
        printf("%s%u",i?",":"",i>=b->states && i<output ? (i-b->states)%2 : 0);
    printf("],\"edges\":[[%u,0,1]",cells+1);
    for (unsigned i=0;i<b->states;++i) {
        for (unsigned bit=0;bit<2;++bit) {
            unsigned edge=b->states+2*i+bit, dest=b->next[i][bit];
            printf(",[%u,%u,1],[%u,%u,%d],[%u,%u,1]",i,edge,cells,edge,bit?1:-1,edge,dest);
            if (b->level[dest]) printf(",[%u,%u,1]",edge,output);
        }
    }
    puts("]}");
#endif
}

#ifdef WORKBENCH_LESSON_CONTROL
#ifdef WORKBENCH_CHECK_TOOL
static int builder_checks, builder_passed;

static int builder_check(state_builder *b,builder_word *mistake) {
    builder_emit(b,"check requested");
    fflush(stdout);
    char line[96],extra;
    if (!fgets(line,sizeof line,stdin)) nc207_fail("missing verifier reply");
    if (!strcmp(line,"PASS\n")) { builder_passed=1; return 0; }
    if (!strcmp(line,"UNKNOWN\n")) return -1;
    unsigned long long bits;
    unsigned ticks;
    if (sscanf(line,"FAIL %llu %u %c",&bits,&ticks,&extra)!=2 || !ticks ||
        ticks>BUILDER_TICKS || bits>builder_mask(ticks)) nc207_fail("invalid failure observation");
    /* Ask for the actual measurement and confirm the discrepancy in the native forecast. */
    return builder_try(b,(builder_word){bits,ticks},mistake)==1 ? 1 : -1;
}
#endif
static unsigned builder_run_lesson(state_builder *b,refinement_cursor *cut,unsigned mode) {
    lesson_control control={0};
    lesson_control_init(&control,mode);
    unsigned published_states=0;
    builder_word mistake={0};
    unsigned phase=lesson_current(&control);
    while (phase<LESSON_FINISHED) {
        int outcome=0;
        switch (phase) {
        case LESSON_REFRESH:
            outcome=builder_refresh(b)?0:-1;
            break;
        case LESSON_EXTEND:
            outcome=builder_extend(b)?0:-1;
            break;
        case LESSON_PUBLISH:
            b->completed_tests=b->tests;
            published_states=b->states;
            builder_load_forecast(b);
            break;
        case LESSON_REVIEW:
#ifdef WORKBENCH_CHECK_TOOL
            if (builder_checks) { outcome=builder_check(b,&mistake); break; }
#endif
            outcome=builder_review(b,&mistake);
            break;
        case LESSON_GUIDED:
            outcome=builder_guided(b,&mistake);
            break;
        case LESSON_RANDOM:
            outcome=builder_random(b,control.input[LESSON_GUIDED_MODE],&mistake);
            break;
        case LESSON_REFINE:
            ++b->sweeps;
            outcome=builder_refine(b,cut,mistake)?0:-1;
            break;
        }
        lesson_event(&control,outcome<0?LESSON_BLOCKED:(outcome?LESSON_CONTRADICTION:LESSON_OK));
        phase=lesson_current(&control);
    }
    b->states=published_states;
    rbla04c_destroy(&control.network);
    return phase;
}
#endif

static int build_from_questions(unsigned seed,unsigned budget,unsigned mode,unsigned continuations) {
    if (!seed || budget<8 || budget>3600 || mode>2 || continuations>=BUILDER_STATES) return 2;
    state_builder b={.states=1,.tests=1,.budget=budget,.random_tests=192};
#ifdef WORKBENCH_HISTORY_WORDS
    history_words_init(&b.words);
#endif
#ifdef WORKBENCH_STATE_LEARNING
    signature_init(&b.signature);
#endif
#ifdef WORKBENCH_STATE_BANK
    for (unsigned i=0;i<continuations;++i) {
        char line[96],extra;
        if (!fgets(line,sizeof line,stdin)) return 2;
        unsigned long long bits;
        unsigned ticks;
        if (sscanf(line,"S %llu %u %c",&bits,&ticks,&extra)!=2 ||
            ticks<1 || ticks>BUILDER_TICKS || bits>builder_mask(ticks)) return 2;
        for (unsigned j=1;j<b.tests;++j) {
            builder_word old=builder_read_word(&b,CONTINUATION_WORD,j);
            if (old.ticks==ticks && old.bits==bits) return 2;
        }
        builder_write_word(&b,CONTINUATION_WORD,b.tests++,(builder_word){bits,ticks});
    }
    state_bank_init(&b.bank);
#else
    if (continuations) return 2;
    builder_init_compare(&b);
#endif
    b.cache=calloc(BUILDER_CACHE,sizeof(builder_receipt));
    b.probed=calloc(budget,sizeof(builder_word));
    if (!b.cache || !b.probed) nc207_fail("allocating measured history");
    support_init256();
#ifdef WORKBENCH_NATIVE_FORECAST
    builder_init_evidence(&b);
#endif
#ifdef WORKBENCH_NATIVE_REFINEMENT
    refinement_cursor cut={0};
    cut_init(&cut);
#endif
#ifdef WORKBENCH_NATIVE_AGENDA
    agenda_init(&b.agenda);
#endif
#ifdef WORKBENCH_TRANSITION_MEMORY
    for (unsigned bank=0;bank<2;++bank) transition_init(&b.transitions[bank]);
#endif
    for (unsigned bit=0;bit<32;++bit) ex256.n.state[ex256.q[bit]]=(seed>>bit)&1u;
    const char *reason="question budget";
    int available=0;
#ifdef WORKBENCH_LESSON_CONTROL
    lesson_cursor_init(&b.scan);
    lesson_cursor_init(&b.prefix);
    random_address_init(&b.address);
    if (builder_run_lesson(&b,&cut,mode)==LESSON_FINISHED) reason="no measured contradiction";
    available=b.states!=0;
    rbla04c_destroy(&b.address.network);
#else
    for (unsigned stage=0;stage<BUILDER_STATES;++stage) {
        /* Keep the last complete candidate if a refinement needs more data. */
        unsigned count=b.states;
#ifndef WORKBENCH_TRANSITION_MEMORY
        unsigned transitions[BUILDER_STATES][2], levels[BUILDER_STATES];
        memcpy(transitions,b.next,sizeof transitions);
        memcpy(levels,b.level,sizeof levels);
#endif
        if (!builder_close_table(&b)) {
            b.states=count;
#ifndef WORKBENCH_TRANSITION_MEMORY
            memcpy(b.next,transitions,sizeof transitions);
            memcpy(b.level,levels,sizeof levels);
#endif
            break;
        }
#ifdef WORKBENCH_STATE_BANK
        b.completed_tests=b.tests;
#endif
#ifdef WORKBENCH_NATIVE_FORECAST
        builder_load_forecast(&b);
#endif
        available=1;
        builder_word mistake;
        int observed=builder_find_disagreement(&b,mode,&mistake);
        if (observed<0) break;
        if (!observed) { reason="no measured contradiction"; break; }
        ++b.sweeps;
#ifdef WORKBENCH_NATIVE_REFINEMENT
        if (!builder_refine(&b,&cut,mistake)) break;
#else
        if (!builder_refine(&b,mistake)) break;
#endif
    }
#endif
#ifdef WORKBENCH_CHECK_TOOL
    if (builder_checks) { available=builder_passed; reason="verifier passed"; }
#endif
    if (available) builder_emit(&b,reason);
    else puts("{\"event\":\"unfinished\"}");
#ifdef WORKBENCH_STATE_BANK
    rbla04c_destroy(&b.bank.network);
#else
    rbla04c_destroy(&b.compare);
#endif
#ifdef WORKBENCH_NATIVE_FORECAST
#ifndef WORKBENCH_TRANSITION_MEMORY
    rbla04c_destroy(&b.forecast);
#endif
    rbla04c_destroy(&b.evidence);
#endif
#ifdef WORKBENCH_NATIVE_REFINEMENT
    rbla04c_destroy(&cut.network);
#endif
#ifdef WORKBENCH_NATIVE_AGENDA
    rbla04c_destroy(&b.agenda.network);
#endif
#ifdef WORKBENCH_TRANSITION_MEMORY
    for (unsigned bank=0;bank<2;++bank) rbla04c_destroy(&b.transitions[bank].network);
#endif
#ifdef WORKBENCH_HISTORY_WORDS
    rbla04c_destroy(&b.words.memory);
    rbla04c_destroy(&b.words.composer);
#endif
#ifdef WORKBENCH_STATE_LEARNING
    rbla04c_destroy(&b.signature.network);
#endif
    rbla04c_destroy(&ex256.n);
    rbla04c_destroy(&sp256.n);
    free(b.probed);
    free(b.cache);
    return 0;
}
