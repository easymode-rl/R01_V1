/* Import the sealed sweep, including its original restart nominations and motor stream. */
#include "../cegis-msg0290/sweep.c"
API uint32_t generator_sample(void){
    bit idle[62]={0};
    run(NOISE,idle,62);
    unsigned sample=0;
    for(int j=0;j<31;j++)sample|=(unsigned)state[NOISE][j]<<j;
    return sample;
}

