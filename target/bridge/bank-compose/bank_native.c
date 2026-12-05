#include <stdint.h>
#include <stddef.h>
#include <string.h>

typedef int (*step_fn)(size_t,size_t,const int32_t*,const size_t*,const uint32_t*,
                       const int32_t*,const size_t*,const uint32_t*,const int32_t*,
                       const uint8_t*,const uint8_t*,uint8_t*);
typedef struct {
    size_t n,m,tap;
    const int32_t *thresholds;
    const size_t *roff;
    const uint32_t *rsrc;
    const int32_t *rw;
    const size_t *ioff;
    const uint32_t *isrc;
    const int32_t *iw;
} network;
static int tick(step_fn step,const network *g,uint8_t *state,const uint8_t *input) {
    uint8_t next[5];
    int rc=step(g->n,g->m,g->thresholds,g->roff,g->rsrc,g->rw,g->ioff,g->isrc,g->iw,state,input,next);
    if(rc) return rc;
    memcpy(state,next,g->n);
    return 0;
}
/* Native sparse threshold graph with independently clocked bank-node registers. */
__declspec(dllexport) int rollout657(
    step_fn step, const network *nets, const int *widths, int node_count,
    const int *outputs, const int *feedback, const int *ports, int episodes, int length,
    const uint8_t *words, uint8_t *result
) {
    for (int e = 0; e < episodes; ++e) {
        uint8_t state[256][5] = {{0}};
        int registers[4] = {0};
        for (int t = 0; t < length; ++t) {
            const int index = e * length + t;
            const int raw = words[index];
            int offset = 0, rail = 0, word = raw;
            for (int group = 0; group <= node_count; ++group) {
                const int is_component = group < node_count;
                const int channels = is_component ? outputs[group] : 2;
                const int pins = is_component
                    ? ((word >> ports[2*group]) & 1) | (((word >> ports[2*group+1]) & 1) << 1)
                      | (registers[group] << 4)
                    : word;
                uint8_t input[8];
                for (int j = 0; j < 8; ++j) input[j] = (pins >> j) & 1;
                int packed = 0;
                for (int c = 0; c < channels; ++c) {
                    const int width = widths[rail++];
                    int value = 0;
                    for (int k = 0; k < width; ++k) {
                        const int ix = offset + k;
                        if (tick(step, nets + ix, state[ix], input)) return 1;
                        const uint8_t bit = state[ix][nets[ix].tap];
                        if (!k) {
                            value = bit;
                        } else {
                            const int gate = offset + width + k - 1;
                            const uint8_t pair[2] = {(uint8_t)value, bit};
                            for (int pulse = 0; pulse < 2; ++pulse)
                                if (tick(step, nets + gate, state[gate], pair)) return 2;
                            value = state[gate][nets[gate].tap];
                        }
                    }
                    if (width) offset += 2 * width - 1;
                    packed |= value << c;
                }
                if (is_component) {
                    registers[group] = 0;
                    for (int k = 0; k < 4; ++k)
                        registers[group] |= ((packed >> feedback[4*group+k]) & 1) << k;
                    word |= (packed & 1) << (4 + group);
                } else {
                    result[index] = (uint8_t)packed;
                }
            }
        }
    }
    return 0;
}

/* One-tick screening uses the exact multiplicity of each public row. */
__declspec(dllexport) int score657(const int *key, const int *hist, int width, int alt)
{
    int sums[256] = {0};
    const int count = 1 << width;
    int hits = 0;
    for (unsigned word = 0; word < (unsigned)count; ++word) {
        int total = 0;
        if (alt) {
            for (int j = 0; j < width; ++j) total += key[j] * ((word >> j) & 1);
        } else if (word) {
            total = sums[word & (word - 1)] + key[__builtin_ctz(word)];
        }
        sums[word] = total;
        hits += hist[(word << 1) | (total > key[9])];
    }
    return hits;
}

__declspec(dllexport) void scan657(int *key, const int *hist, int width, int alt, int *out)
{
    static const int steps[6] = {-1, 1, -2, 2, -4, 4};
    unsigned slots = 0;
    out[slots++] = score657(key, hist, width, alt);
    for (int j = 0; j <= width; ++j) {
        const int axis = j == width ? 9 : j;
        const int bound = axis == 9 ? 64 : 8;
        const int old = key[axis];
        for (int edit = 0; edit < 6; ++edit) {
            const int v = old + steps[edit];
            key[axis] = v < -bound ? -bound : (v > bound ? bound : v);
            out[slots++] = score657(key, hist, width, alt);
        }
        key[axis] = old;
    }
}

