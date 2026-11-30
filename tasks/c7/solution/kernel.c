/* Exact sliding order statistics for integer image planes. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>

static int border(int i, int n, int nearest) {
    if ((unsigned)i < (unsigned)n) return i;
    if (nearest) return i < 0 ? 0 : n - 1;
    int j = i % (2 * n);
    if (j < 0) j += 2 * n;
    return j < n ? j : 2*n - 1 - j;
}

typedef struct { int y, left, right; } Span;
typedef struct {
    int low[65536], middle[4096], high[256], top[16];
} Tree;

static inline void update(Tree *t, unsigned v, int delta, int wide) {
    t->low[v] += delta;
    t->middle[v >> 4] += delta;
    if (wide) {
        t->high[v >> 8] += delta;
        t->top[v >> 12] += delta;
    }
}
static inline int descend(const int *bins, int *rank) {
    int j=0;
    while (j<15 && *rank >= bins[j]) { *rank -= bins[j]; ++j; }
    return j;
}
static inline unsigned select_at(const Tree *t, int rank, int wide) {
    unsigned b=0;
    if (wide) {
        b=descend(t->top, &rank);
        b=b*16+descend(t->high+b*16,&rank);
    }
    b=b*16+descend(t->middle+b*16,&rank);
    return b*16+descend(t->low+b*16,&rank);
}
static inline void exchange(uint16_t *a, uint16_t *b) {
    uint16_t lo=*a<*b?*a:*b, hi=*a<*b?*b:*a;
    *a=lo; *b=hi;
}
static inline uint16_t median9(uint16_t a[9]) {
#define E(i,j) exchange(&a[i], &a[j])
    E(1,2); E(4,5); E(7,8); E(0,1); E(3,4); E(6,7);
    E(1,2); E(4,5); E(7,8); E(0,3); E(5,8); E(4,7);
    E(3,6); E(1,4); E(2,5); E(4,7); E(4,2); E(6,4); E(4,2);
#undef E
    return a[4];
}
/* The caller validates sizes/ranks. Plane-major packed output; byte strides
   describe the input even for flipped or subsampled arrays. */
int rank_kernel(const char *src, int bytes, int h, int w, ptrdiff_t sy, ptrdiff_t sx,
                const uint8_t *mask, int mh, int mw, int oy, int ox, int nearest,
                int y0, int x0, int oh, int ow, const int *ranks, int nr, void *dst) {
    int ph=oh+mh-1, pw=ow+mw-1, ns=0, wide=bytes==2;
    uint16_t *pad=malloc((size_t)ph*pw*sizeof(*pad));
    Span *spans=malloc((size_t)mh*mw*sizeof(*spans));
    int *xs=malloc((size_t)pw*sizeof(*xs));
    Tree *t=calloc(1,sizeof(*t));
    if (!pad || !spans || !xs || !t) {
        free(t); free(xs); free(spans); free(pad); return 0;
    }
    for (int y=0;y<mh;++y) for (int x=0;x<mw;) {
        if (!mask[y*mw+x]) { ++x; continue; }
        int left=x++;
        while (x<mw && mask[y*mw+x]) ++x;
        spans[ns++]=(Span){y,left,x};
    }
    for (int x=0;x<pw;++x) xs[x]=border(x0+x-mw/2-ox,w,nearest);
    unsigned maximum=0, distinct=0;
    uint64_t presence[1024]={0};
    uint16_t originals[256];
    int try_compact=(bytes==2 && (size_t)ph*pw>=1600);
    for (int y=0;y<ph;++y) {
        const char *row=src+sy*border(y0+y-mh/2-oy,h,nearest);
        for (int x=0;x<pw;++x) {
            const char *p=row+sx*xs[x];
            uint16_t value;
            if (bytes==1) value=*(const uint8_t *)p;
            else memcpy(&value,p,2);
            pad[y*pw+x]=value;
            if (value>maximum) maximum=value;
            if (try_compact && distinct<=256) {
                uint64_t bit=UINT64_C(1)<<(value&63);
                if (!(presence[value>>6]&bit)) {
                    presence[value>>6]|=bit;
                    ++distinct;
                }
            }
        }
    }
    wide=maximum>255;
    int compact=wide && try_compact && distinct<=256;
    if (compact) {
        uint8_t map[65536];
        unsigned id=0;
        for (unsigned group=0;group<1024;++group) {
            uint64_t bits=presence[group];
            while (bits) {
                unsigned v=group*64+__builtin_ctzll(bits);
                map[v]=id;
                originals[id++]=v;
                bits &= bits-1;
            }
        }
        for (size_t q=0;q<(size_t)ph*pw;++q) pad[q]=map[pad[q]];
        wide=0;
    }
    if (bytes==1 && mh==3 && mw==3 && ns==3 && nr==1 && ranks[0]==4 &&
        spans[0].right-spans[0].left+spans[1].right-spans[1].left+
        spans[2].right-spans[2].left==9) {
        for (int y=0;y<oh;++y) for (int x=0;x<ow;++x) {
            const uint16_t *p=&pad[y*pw+x];
            uint16_t a[9]={p[0],p[1],p[2],p[pw],p[pw+1],p[pw+2],p[2*pw],p[2*pw+1],p[2*pw+2]};
            ((uint8_t *)dst)[y*ow+x]=median9(a);
        }
    } else {
        for (int y=0;y<oh;++y) {
            if (wide) memset(t,0,sizeof(*t));
            else { memset(t->low,0,256*sizeof(int)); memset(t->middle,0,16*sizeof(int)); }
            for (int j=0;j<ns;++j) {
                const Span s=spans[j];
                const uint16_t *p=pad+(y+s.y)*pw;
                for (int i=s.left;i<s.right;++i) update(t,p[i],1,wide);
            }
            for (int x=0;x<ow;++x) {
                for (int i=0;i<nr;++i) {
                    unsigned value=select_at(t,ranks[i],wide);
                    if (compact) value=originals[value];
                    size_t k=((size_t)i*oh+y)*ow+x;
                    if (bytes==1) ((uint8_t *)dst)[k]=value;
                    else ((uint16_t *)dst)[k]=value;
                }
                if (x+1<ow) for (int j=0;j<ns;++j) {
                    const Span s=spans[j];
                    const uint16_t *p=pad+(y+s.y)*pw+x;
                    update(t,p[s.left],-1,wide); update(t,p[s.right],1,wide);
                }
            }
        }
    }
    free(t); free(xs); free(spans); free(pad);
    return 1;
}
