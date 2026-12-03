/* Import the sealed sweep, including its original restart nominations and motor stream. */
/* In-process adapter for the verified, unmodified Role 21 scan graph. */
#include "../cegis-msg0289/bridge.c"
/* Diagnostic evaluator: a ternary row code contains its input weight and five
   recurrent weights. All five cells update synchronously, from reset per word. */
#include <stdint.h>
#include <stddef.h>

static unsigned char row_bit[729][64];
static uint64_t power3[30];

__declspec(dllexport) void initialize_tables(void) {
    uint64_t p=1;
    for(int i=0;i<30;i++){power3[i]=p;p*=3;}
    for(int row=0;row<729;row++){
        for(int in=0;in<2;in++) for(int state=0;state<32;state++){
            int code=row, total=in*(code%3-1);code/=3;
            for(int j=0;j<5;j++){total+=((state>>j)&1)*(code%3-1);code/=3;}
            row_bit[row][in*32+state]=(unsigned char)(total>0);
        }
    }
}

static void evaluate(uint64_t key,const uint8_t *bits,const int *ends,const uint8_t *labels,
                     int n,uint64_t *pub,int *score){
    const uint8_t *r[5];
    for(int i=0;i<5;i++){r[i]=row_bit[key%729];key/=729;}
    uint8_t transition[64];
    for(int j=0;j<64;j++)
        transition[j]=r[0][j]|r[1][j]<<1|r[2][j]<<2|r[3][j]<<3|r[4][j]<<4;
    uint64_t result=0;int hits=0;
    for(int t=0;t<n;t++){
        int s=0;
        for(int j=ends[t];j<ends[t+1];j++)s=transition[s+bits[j]*32];
        int bit=(labels[t]>>(1+(s>>4)))&1;
        if(t<64)result|=(uint64_t)bit<<t;
        hits+=bit==(labels[t]&1);
    }
    *pub=result;*score=hits;
}

__declspec(dllexport) void grade(uint64_t key,const uint8_t *bits,const int *ends,
                                const uint8_t *labels,int n,uint64_t *pub,int *score){
    evaluate(key,bits,ends,labels,n,pub,score);
}

__declspec(dllexport) void neighbors(uint64_t key,const uint8_t *bits,const int *ends,
                   const uint8_t *labels,int n,uint64_t *keys,uint64_t *pub,int *scores){
    uint64_t code=key;
    for(int i=0;i<30;i++){
        int old=(int)(code%3);code/=3;
        for(int d=1;d<=2;d++){
            int at=2*i+d-1;
            keys[at]=key+(uint64_t)(((old+d)%3)-old)*power3[i];
            evaluate(keys[at],bits,ends,labels,n,&pub[at],&scores[at]);
        }
    }
}


/* Cursor rail read at the beginning of each slot. The completion rail ends a scan. */
static bit scan_frame[6][13];
API void scan_begin(unsigned count){
    if(!count || count>4096)abort();
    memset(state[CURSOR],0,sizeof(state[CURSOR]));
    for(int t=0;t<6;t++)
        for(int j=0;j<12;j++)scan_frame[t][j]=((count-1)>>j)&1;
    scan_frame[0][12]=0;
    run(CURSOR,scan_frame[0],4);
}
API unsigned scan_slot(void){
    unsigned slot=0;
    for(int j=0;j<12;j++)slot|=(unsigned)state[CURSOR][j]<<j;
    return slot;
}
API int scan_next(void){
    scan_frame[0][12]=1;
    run(CURSOR,scan_frame[0],6);
    return state[CURSOR][12];
}
static int decide(int improved){
    bit ballot[2][3]={{0}},decision[2][4]={{0}};
    ballot[0][0]=ballot[1][0]=(bit)improved;
    run(BALLOT,ballot[0],2);
    int pick=read_onehot(BALLOT,ballot_tap);
    decision[0][pick]=decision[1][pick]=1;
    run(RESTLESS,decision[0],2);
    int lane=read_onehot(RESTLESS,rest_tap);
    return pick==3?4+lane:lane;
}
typedef struct {
    uint64_t path,best_key,raw_key;
    int count,action,raw_score,root_index;
} Sweep;
API void neighborhood(uint64_t parent,const uint8_t *bits,const int *ends,const uint8_t *labels,
                      int n,uint64_t public_labels,Sweep *o){
    int base;
    uint64_t column;
    evaluate(parent,bits,ends,labels,n,&column,&base);
    int best=base;
    *o=(Sweep){.path=1469598103934665603ULL,.best_key=parent,.raw_score=-1,.root_index=-1};
    scan_begin(60);
    do{
        unsigned slot=scan_slot();
        if(slot>=60 || o->count>=60)abort();
        uint64_t power=power3[slot/2];
        int old=(int)(parent/power%3),value=(old+1+(slot%2))%3;
        uint64_t child=parent+power*(uint64_t)(value-old);
        int grade;
        evaluate(child,bits,ends,labels,n,&column,&grade);
        int raw=64-__builtin_popcountll(column^public_labels);
        if(raw>o->raw_score){o->raw_score=raw;o->raw_key=child;} /* telemetry only */
        int replace=higher(grade,best);
        if(replace){best=grade;o->best_key=child;}
        o->path=(o->path^(slot+64u*(grade+256u*replace)))*1099511628211ULL;
        o->count++;
        if(grade==n){o->best_key=child;o->action=255;return;} /* examiner submission */
    }while(!scan_next());
    o->action=decide(higher(best,base));
    if(o->action>=4){
        unsigned nominations[3]={motor_word()%30,motor_word()%30,motor_word()%30};
        o->root_index=nominations[o->action-4];
    }
}


API uint32_t generator_sample(void){
    bit idle[62]={0};
    run(NOISE,idle,62);
    unsigned sample=0;
    for(int j=0;j<31;j++)sample|=(unsigned)state[NOISE][j]<<j;
    return sample;
}

