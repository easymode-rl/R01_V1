/* A bounded recurrent enumerator for tests of the form access + middle +
   continuation. Lower fields carry into the next field on a measured step. */
enum { AGENDA_CONT, AGENDA_BITS, AGENDA_ACCESS, AGENDA_LENGTH, AGENDA_FIELDS };
enum { AGENDA_ACCESS_LIMIT=5, AGENDA_STEP=10, AGENDA_PORTS };

typedef struct {
    rbla04c_network network;
    unsigned cells[AGENDA_FIELDS][5],done;
    uint8_t input[AGENDA_PORTS];
} question_agenda;

static const unsigned agenda_width[AGENDA_FIELDS]={5,3,5,2};

static void agenda_init(question_agenda *agenda) {
    nc207_builder graph={0};
    unsigned last[AGENDA_FIELDS];
    for (unsigned field=0;field<AGENDA_FIELDS;++field)
        for (unsigned bit=0;bit<agenda_width[field];++bit)
            agenda->cells[field][bit]=nc207_node(&graph,0);
    unsigned small=agenda->cells[AGENDA_LENGTH][0];
    unsigned large=agenda->cells[AGENDA_LENGTH][1];
    unsigned one=nc207_node(&graph,-1);
    unsigned middle_limit[3]={one,na208_or(&graph,small,large),large};

    last[AGENDA_LENGTH]=large;
    for (unsigned field=0;field<AGENDA_LENGTH;++field) {
        last[field]=nc207_node(&graph,-1);
        for (unsigned bit=0;bit<agenda_width[field];++bit) {
            unsigned limit;
            if (field==AGENDA_BITS) limit=middle_limit[bit];
            else limit=model_port((field==AGENDA_ACCESS ? AGENDA_ACCESS_LIMIT : 0)+bit);
            unsigned differs=na208_xor(&graph,agenda->cells[field][bit],limit);
            nc207_edge(&graph,differs,last[field],-1);
        }
    }
    for (unsigned field=0;field<AGENDA_FIELDS;++field) {
        unsigned enable=nc207_node(&graph,field);
        nc207_edge(&graph,model_port(AGENDA_STEP),enable,1);
        for (unsigned earlier=0;earlier<field;++earlier)
            nc207_edge(&graph,last[earlier],enable,1);
        for (unsigned bit=0;bit<agenda_width[field];++bit) {
            unsigned carry=nc207_node(&graph,(int)bit-1);
            for (unsigned low=0;low<bit;++low)
                nc207_edge(&graph,agenda->cells[field][low],carry,1);
            unsigned current=agenda->cells[field][bit];
            unsigned raised=na208_xor(&graph,current,carry);
            unsigned next=nc207_node(&graph,0);
            nc207_edge(&graph,raised,next,1);
            nc207_edge(&graph,last[field],next,-1);
            na208_store(&graph,current,next,enable);
        }
    }
    unsigned exhausted=nc207_node(&graph,AGENDA_FIELDS);
    nc207_edge(&graph,model_port(AGENDA_STEP),exhausted,1);
    for (unsigned field=0;field<AGENDA_FIELDS;++field)
        nc207_edge(&graph,last[field],exhausted,1);
    agenda->done=nc207_node(&graph,0);
    nc207_edge(&graph,exhausted,agenda->done,1);
    nc207_edge(&graph,agenda->done,agenda->done,1);
    finish256(&graph,&agenda->network,AGENDA_PORTS);
}

static void agenda_tick(question_agenda *agenda,unsigned step,unsigned ticks) {
    agenda->input[AGENDA_STEP]=step;
    for (unsigned tick=0;tick<ticks;++tick)
        if (rbla04c_tick(&agenda->network,agenda->input)) nc207_fail("advancing recurrent question agenda");
}

static void agenda_start(question_agenda *agenda,unsigned states,unsigned tests) {
    memset(agenda->network.state,0,agenda->network.cells);
    for (unsigned bit=0;bit<5;++bit) {
        agenda->input[bit]=((tests-1)>>bit)&1u;
        agenda->input[AGENDA_ACCESS_LIMIT+bit]=((states-1)>>bit)&1u;
    }
    agenda_tick(agenda,0,8);
}

static void agenda_next(question_agenda *agenda) {
    agenda_tick(agenda,1,1);
    agenda_tick(agenda,0,8);
}

static unsigned agenda_read(const question_agenda *agenda,unsigned field) {
    unsigned value=0;
    for (unsigned bit=0;bit<agenda_width[field];++bit)
        value|=(unsigned)agenda->network.state[agenda->cells[field][bit]]<<bit;
    return value;
}

static int verify_question_agenda(void) {
    question_agenda agenda={0};
    agenda_init(&agenda);
    unsigned counts[]={1,2,3,7,16,31,32};
    for (unsigned a=0;a<sizeof counts/sizeof *counts;++a) {
        for (unsigned b=0;b<sizeof counts/sizeof *counts;++b) {
            agenda_start(&agenda,counts[a],counts[b]);
            for (unsigned length=1;length<=3;++length)
                for (unsigned state=0;state<counts[a];++state)
                    for (unsigned bits=0;bits<(1u<<length);++bits)
                        for (unsigned test=0;test<counts[b];++test) {
                            if (agenda.network.state[agenda.done] ||
                                agenda_read(&agenda,AGENDA_ACCESS)!=state ||
                                agenda_read(&agenda,AGENDA_CONT)!=test ||
                                agenda_read(&agenda,AGENDA_LENGTH)+1!=length ||
                                agenda_read(&agenda,AGENDA_BITS)!=bits)
                                nc207_fail("recurrent question agenda skipped or repeated a candidate");
                            agenda_next(&agenda);
                        }
            if (!agenda.network.state[agenda.done]) nc207_fail("recurrent question agenda did not stop");
            agenda_start(&agenda,32,32);
            for (unsigned step=0;step<63;++step) agenda_next(&agenda);
        }
    }
    rbla04c_destroy(&agenda.network);
    puts("recurrent question agenda verified");
    return 0;
}
