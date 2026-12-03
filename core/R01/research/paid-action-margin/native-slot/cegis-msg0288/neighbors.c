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
        int bit=s>>4;
        if(t<64)result|=(uint64_t)bit<<t;
        hits+=bit==labels[t];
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
