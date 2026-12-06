/* Run the learned circuit itself to evaluate a hypothesis. The index rails
   expose the active state for the next evidence request. They do not feed
   back into the circuit being taught. */
#ifdef WORKBENCH_TRANSITION_MEMORY
static void builder_load_forecast(state_builder *b) {
    b->published^=1u;
}

static void builder_forecast_reset(state_builder *b) {
    transition_reset(&b->transitions[b->published]);
}

static void builder_forecast_step(state_builder *b,unsigned bit) {
    transition_step(&b->transitions[b->published],bit);
}

static learned_transition builder_forecast_read(const state_builder *b) {
    const transition_memory *memory=&b->transitions[b->published];
    return transition_decode(memory,memory->active);
}

static unsigned builder_forecast_state(const state_builder *b) {
    return builder_forecast_read(b).destination;
}

static unsigned builder_forecast_value(const state_builder *b) {
    return builder_forecast_read(b).output;
}
#else
static void builder_load_forecast(state_builder *b) {
    rbla04c_destroy(&b->forecast);
    nc207_builder net=builder_layout(b);
    b->forecast_output=net.nc-1;
    unsigned edges=net.ne;
    for (unsigned bit=0;bit<STATE_BANK_INDEX_BITS;++bit) {
        unsigned index=b->forecast_index[bit]=nc207_node(&net,0);
        for (unsigned edge=0;edge<edges;++edge) {
            unsigned dest=net.d[edge];
            if (dest<b->states && ((dest>>bit)&1u))
                nc207_edge(&net,net.s[edge],index,1);
        }
    }
    finish256(&net,&b->forecast,2);
}

static void builder_forecast_reset(state_builder *b) {
    uint8_t reset[2]={0,1};
    memset(b->forecast.state,0,b->forecast.cells);
    if (rbla04c_tick(&b->forecast,reset)) nc207_fail("resetting recurrent prediction");
}

static void builder_forecast_step(state_builder *b,unsigned bit) {
    uint8_t input[2]={bit,0};
    for (unsigned tick=0;tick<2;++tick)
        if (rbla04c_tick(&b->forecast,input)) nc207_fail("running recurrent prediction");
}

static unsigned builder_forecast_state(const state_builder *b) {
    unsigned index=0;
    for (unsigned bit=0;bit<STATE_BANK_INDEX_BITS;++bit)
        index|=(unsigned)b->forecast.state[b->forecast_index[bit]]<<bit;
    return index;
}

static unsigned builder_forecast_value(const state_builder *b) {
    return b->forecast.state[b->forecast_output];
}
#endif

static void builder_init_evidence(state_builder *b) {
    nc207_builder net={0};
    nc207_node(&net,0);
    nc207_node(&net,0);
    nc207_node(&net,0);
    nc207_node(&net,2);
    nc207_edge(&net,0,0,-1);
    nc207_edge(&net,model_port(0),0,-1);
    nc207_edge(&net,model_port(1),0,1);
    nc207_edge(&net,model_port(0),1,1);
    nc207_edge(&net,model_port(1),1,-1);
    nc207_edge(&net,0,2,1);
    nc207_edge(&net,1,2,1);
    nc207_edge(&net,0,3,-1);
    b->contradiction=2;
    finish256(&net,&b->evidence,2);
}

static unsigned builder_outcomes_disagree(state_builder *b,unsigned before,unsigned after) {
    uint8_t input[2]={before,after};
    for (unsigned tick=0;tick<2;++tick)
        if (rbla04c_tick(&b->evidence,input)) nc207_fail("comparing recurrent prediction with evidence");
    return b->evidence.state[b->contradiction];
}

static unsigned builder_forecast_mismatch(state_builder *b,builder_word word,unsigned measured) {
    builder_receipt *receipt=builder_lookup(b,word);
    unsigned stage=b->sweeps+1;
    if (receipt->valid && receipt->checked_stage==stage) return receipt->mismatch;
    builder_forecast_reset(b);
    for (unsigned tick=0;tick<word.ticks;++tick)
        builder_forecast_step(b,(word.bits>>tick)&1u);
    unsigned predicted=builder_forecast_value(b);
    unsigned mismatch=builder_outcomes_disagree(b,predicted,measured);
    if (receipt->valid) {
        receipt->checked_stage=stage;
        receipt->mismatch=mismatch;
    }
    return mismatch;
}
