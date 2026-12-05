#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t U;
#define API __declspec(dllexport)
#define WIDTH 70
#define COUNT 64
#define FROZEN_SHELF_STRIDE 90
#define TAGS 16

static unsigned cell_word(const int *key,unsigned old,unsigned pins,unsigned width,int replay) {
    unsigned result=0,address=pins|(old<<width), size=width+7;
    for (int j=0;j<6;j++) {
        const int *w=key+size*j;
        int total=0;
        for (unsigned i=0;i<size-1;i++) {
            unsigned k=replay?size-2-i:i;
            if ((address>>k)&1) total+=w[k];
        }
        result|=(total>w[size-1])<<j;
    }
    return result;
}

static unsigned recalled(const int *key,unsigned id,unsigned state,unsigned pins,unsigned tag,
                         unsigned width,U *memo,int replay) {
    unsigned ix=(id*64+state)*TAGS+tag;
    if (memo[ix]==255) memo[ix]=cell_word(key,state,pins,width,replay);
    return memo[ix];
}

static int score(const int *key,const uint16_t *pins,const U *tags,const uint16_t *panels,
                 const int *frozen,int forced,int replay) {
    U memo[9*64*TAGS];
    memset(memo,255,sizeof(memo));
    int total=3200;
    for (int i=0;i<32;i++) {
        unsigned top=0,shelves[8]={0};
        for (int j=0;j<4;j++) {
            int entry=4*i+j;
            unsigned shelf;
            if (forced>=0) shelf=(unsigned)forced;
            else {
                top=recalled(key,0,top,pins[entry],tags[entry],10,memo,replay);
                shelf=top&7;
            }
            const int *shelf_keys=forced>=0 ? key : frozen+shelf*FROZEN_SHELF_STRIDE;
            shelves[shelf]=recalled(shelf_keys,shelf+1,shelves[shelf],pins[entry]&(shelf==7?1023:255),
                                     tags[entry],shelf==7?10:8,memo,replay);
            unsigned address=8*shelf+(shelves[shelf]&7);
            unsigned outcome=panels[64*entry+address];
            total+=(outcome&511)-100;
            if (!(outcome&512)) break;
        }
    }
    return total;
}

API int grade(const int *key,const uint16_t *pins,const U *tags,const uint16_t *panels,
              const int *frozen,int forced,int replay) {
    return score(key,pins,tags,panels,frozen,forced,replay);
}

API void scan(int *key,const uint16_t *pins,const U *tags,const uint16_t *panels,
              const int *frozen,int forced,int replay,
              const uint16_t *slots,int count,int *out) {
    const int steps[]={-1,1,-2,2,-4,4};
    for (int i=0;i<count;i++) {
        int token=slots[i],j=token/6,old=key[j],value=old+steps[token%6],limit=(j%17==16)?64:8;
        key[j]=value>limit?limit:value< -limit?-limit:value;
        out[i]=score(key,pins,tags,panels,frozen,forced,replay);
        key[j]=old;
    }
}

typedef int (*step_fn)(size_t,size_t,const int32_t *,const size_t *,const uint32_t *,
    const int32_t *,const size_t *,const uint32_t *,const int32_t *,const U *,const U *,U *);
typedef struct {
    size_t n,m;
    const int32_t *th;
    const size_t *ro;
    const uint32_t *rs;
    const int32_t *rw;
    const size_t *io;
    const uint32_t *is;
    const int32_t *iw;
} Net;
typedef struct {
    unsigned first,second,projection,input_width,tap,bits;
} Skill;

static unsigned fire(step_fn fn,const Net *net,unsigned q,unsigned p,int *error) {
#ifdef PACK_PORTS
    U state[6]={q&1,(q>>1)&1,(q>>2)&1,(q>>3)&1,(q>>4)&1,(q>>5)&1};
    U inputs[10]={p&1,(p>>1)&1,(p>>2)&1,(p>>3)&1,(p>>4)&1,(p>>5)&1,(p>>6)&1,(p>>7)&1,(p>>8)&1,(p>>9)&1};
    U out[6]={0};
#else
    U state[6],inputs[9],out[6];
    for (unsigned i=0;i<net->n;i++) state[i]=(q>>i)&1;
    for (unsigned i=0;i<net->m;i++) inputs[i]=(p>>i)&1;
#endif
    *error|=fn(net->n,net->m,net->th,net->ro,net->rs,net->rw,
               net->io,net->is,net->iw,state,inputs,out);
#ifdef PACK_PORTS
    return out[0]|(unsigned)out[1]<<1|(unsigned)out[2]<<2|(unsigned)out[3]<<3|
           (unsigned)out[4]<<4|(unsigned)out[5]<<5;
#else
    unsigned result=0;
    for (unsigned i=0;i<net->n;i++) result|=(unsigned)out[i]<<i;
    return result;
#endif
}

static unsigned execute(step_fn fn,const Net *nets,const Skill *s,unsigned q,unsigned bus,int *error) {
    unsigned con=s->projection;
    unsigned pins=((bus>>(con&15))&1)|(((bus>>((con>>4)&15))&1)<<1)|
                  (((bus>>((con>>8)&15))&1)<<2);
    unsigned next=fire(fn,nets+s->first,q,s->second ? pins|(q<<s->input_width) : pins,error);
    if (s->second) next=fire(fn,nets+s->second,q,pins|(next<<s->input_width),error);
    return next;
}

API int rollout(step_fn fn,const Net *nets,const Skill *skills,int mode,const U *panels,
                const uint16_t *sensor,const uint16_t *world,unsigned count,unsigned stages,
                uint32_t *trace,uint64_t *calls) {
    int error=0;
    memset(calls,0,73*sizeof(*calls));
    for (unsigned e=0;e<count;e++) {
        unsigned top=0,shelves[8]={0},serial=0;
        const U *panel=panels+WIDTH*e;
        uint32_t *result=trace+128*e;
        memset(result,255,128*sizeof(*result));
        int failed=0;
        for (unsigned j=0;j<stages && !failed;j++) {
            unsigned env=panel[j],p=env==0?4:env==1?2*(panel[4]+1):0;
            unsigned local=0,goal=0;
            unsigned ext=env==0?panel[6]:env==2?panel[38]:0;
            unsigned raw=sensor[(env*16+p)*4+ext];
            unsigned router=(raw&511)|(((raw>>10)&1)<<9);
            if (mode==3) top=0;
            else {
                top=fire(fn,nets,top,router,&error);
                calls[64]++;
            }
            unsigned shelf=top&7;
            if (mode==4) shelves[shelf]=0;
            else {
                shelves[shelf]=fire(fn,nets+1+shelf,shelves[shelf],router,&error);
                calls[65+shelf]++;
            }
            unsigned address=8*shelf+(shelves[shelf]&7);
            const Skill *skill=skills+address;
            for (unsigned age=0;age<32;age++) {
                ext=env==0?panel[6+age]:env==2?panel[38+age]:0;
                unsigned ix=(env*16+p)*4+ext;
                raw=sensor[ix];
                if (mode==2) {
                    unsigned candidates[64];
                    for (unsigned k=0;k<64;k++) {
                        candidates[k]=execute(fn,nets,skills+k,k==address?local:0,raw,&error);
                        calls[k]++;
                    }
                    local=candidates[address];
                } else {
                    local=execute(fn,nets,skill,local,raw,&error);
                    calls[address]++;
                }
                unsigned action=(local>>skill->tap)&((1u<<skill->bits)-1);
                unsigned plant=world[4*ix+action];
                p=plant&15;
                goal+=plant>>6;
                unsigned done=!(plant&16) && ((env==0 && age==31)||(env==1 && goal>=2)||
                                               (env==2 && age==31 && goal>=3)||
                                               (env==3 && age==31 && goal>=8));
                result[serial++]=plant|(action<<9)|(address<<11)|(local<<17)|(env<<23)|(done<<25)|
                                 ((age==0)<<26)|(shelf<<27);
                if (done) break;
                if ((plant&16)||age==31) {failed=1;break;}
            }
        }
    }
    return error;
}
