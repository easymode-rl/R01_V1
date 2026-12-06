/* Map the upper half of a native random draw to an occupied state address.
   One recurrent reduction step shifts in a bit and subtracts the bound
   whenever the result would remain nonnegative. */
enum { ADDRESS_WIDTH=STATE_BANK_INDEX_BITS+1, ADDRESS_BIT=ADDRESS_WIDTH, ADDRESS_LOAD, ADDRESS_PORTS };

typedef struct {
    rbla04c_network network;
    unsigned remainder[ADDRESS_WIDTH];
} random_address;

static void random_address_init(random_address *address) {
    nc207_builder graph={0};
    unsigned value[ADDRESS_WIDTH],generate[ADDRESS_WIDTH],propagate[ADDRESS_WIDTH];
    unsigned borrow[ADDRESS_WIDTH+1];
    for (unsigned bit=0;bit<ADDRESS_WIDTH;++bit)
        address->remainder[bit]=nc207_node(&graph,0);
    value[0]=model_port(ADDRESS_BIT);
    for (unsigned bit=1;bit<ADDRESS_WIDTH;++bit) value[bit]=address->remainder[bit-1];
    borrow[0]=nc207_node(&graph,0);
    for (unsigned bit=0;bit<ADDRESS_WIDTH;++bit) {
        unsigned inverted=na208_not(&graph,value[bit]);
        generate[bit]=na208_and(&graph,inverted,model_port(bit));
        propagate[bit]=na208_or(&graph,inverted,model_port(bit));
        borrow[bit+1]=nc207_node(&graph,0);
        for (unsigned first=0;first<=bit;++first) {
            unsigned term=nc207_node(&graph,bit-first);
            nc207_edge(&graph,generate[first],term,1);
            for (unsigned later=first+1;later<=bit;++later)
                nc207_edge(&graph,propagate[later],term,1);
            nc207_edge(&graph,term,borrow[bit+1],1);
        }
    }
    unsigned underflow=borrow[ADDRESS_WIDTH];
    unsigned subtract=na208_not(&graph,underflow);
    for (unsigned bit=0;bit<ADDRESS_WIDTH;++bit) {
        unsigned reduced=na208_xor(&graph,na208_xor(&graph,value[bit],model_port(bit)),borrow[bit]);
        unsigned use_reduced=na208_and(&graph,reduced,subtract);
        unsigned use_original=na208_and(&graph,value[bit],underflow);
        unsigned next=na208_or(&graph,use_reduced,use_original);
        na208_store(&graph,address->remainder[bit],next,model_port(ADDRESS_LOAD));
    }
    finish256(&graph,&address->network,ADDRESS_PORTS);
}

static void random_address_tick(random_address *address,const uint8_t *ports,unsigned count) {
    for (unsigned i=0;i<count;++i)
        if (rbla04c_tick(&address->network,ports)) nc207_fail("reducing native random address");
}

static unsigned random_address_read(random_address *address,unsigned value,unsigned bound) {
    uint8_t ports[ADDRESS_PORTS]={0};
    memset(address->network.state,0,address->network.cells);
    for (unsigned bit=0;bit<ADDRESS_WIDTH;++bit) ports[bit]=(bound>>bit)&1u;
    for (unsigned n=16;n>0;--n) {
        ports[ADDRESS_BIT]=(value>>(n-1))&1u;
        random_address_tick(address,ports,8);
        ports[ADDRESS_LOAD]=1;
        random_address_tick(address,ports,1);
        ports[ADDRESS_LOAD]=0;
        random_address_tick(address,ports,1);
    }
    unsigned index=0;
    for (unsigned bit=0;bit<ADDRESS_WIDTH;++bit)
        index|=(unsigned)address->network.state[address->remainder[bit]]<<bit;
    return index;
}

static int verify_random_address(void) {
    random_address address={0};
    random_address_init(&address);
    for (unsigned bound=1;bound<=BUILDER_STATES;++bound) {
        for (unsigned input=0;input<65536;input+=257)
            if (random_address_read(&address,input,bound)!=input%bound)
                nc207_fail("native random address selected a wrong state");
        for (unsigned bit=0;bit<16;++bit)
            if (random_address_read(&address,1u<<bit,bound)!=(1u<<bit)%bound)
                nc207_fail("native random address lost a bit");
    }
    rbla04c_destroy(&address.network);
    puts("recurrent random address verified");
    return 0;
}
