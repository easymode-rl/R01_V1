/* Data transport and answer counting only. Every binder tick executes in the standard sparse CPU DLL. */
#include <stdint.h>
__declspec(dllexport) void words64(uint64_t a,uint64_t b,uint8_t*out) {
  for(int i=0;i<64;i++)for(int tick=0;tick<2;tick++){int j=4*i+2*tick;out[j]=(a>>i)&1;out[j+1]=(b>>i)&1;}
}
__declspec(dllexport) void tally(const uint8_t*trace,int n,const int*taps,uint64_t y,int*scores) {
  for(int j=0;j<16;j++){int s=0;for(int i=0;i<64;i++)s+=trace[(2*i+1)*n+taps[j]]==((y>>i)&1);scores[j]=s;}
}
__declspec(dllexport) void pulse_stream(const uint8_t*a,int na,int ai,int flipA,const uint8_t*b,int nb,int bi,int flipB,
                                       int length,uint8_t*out) {
  for(int i=0;i<length;i++){int x=a[i*na+ai];int y=b?b[i*nb+bi]:0;
    out[i*4]=out[i*4+2]=x;out[i*4+1]=out[i*4+3]=y;}
}


__declspec(dllexport) void polarity_frames(const uint8_t *data,int width,int source,int count,int flip,uint8_t *frames){
    for(int i=0;i<=count;i++){int event=i<count?i:count-1;frames[2*i]=data[event*width+source];frames[2*i+1]=flip;}
}
