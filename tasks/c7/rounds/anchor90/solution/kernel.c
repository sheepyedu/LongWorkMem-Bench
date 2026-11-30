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
/* Coarse and fine counts fit in 16 bits for the supported 127x127 footprint. */
typedef struct {
    uint16_t bins[65536], mid[4096], high[256], top[16];
} Tree;

static inline void update(Tree *t, unsigned v, int delta, int bits) {
    t->bins[v] += delta;
    if (bits>4) t->mid[v >> 4] += delta;
    if (bits > 8) t->high[v >> 8] += delta;
    if (bits > 12) t->top[v >> 12] += delta;
}
#if defined(__aarch64__)
#include <arm_neon.h>
static inline uint16x8_t prefix8(uint16x8_t v) {
    const uint16x8_t zero=vdupq_n_u16(0);
    v=vaddq_u16(v,vextq_u16(zero,v,7));
    v=vaddq_u16(v,vextq_u16(zero,v,6));
    return vaddq_u16(v,vextq_u16(zero,v,4));
}
#endif
static inline int descend(const uint16_t *bins, int *rank) {
#if defined(__aarch64__)
    uint16x8_t prefix=prefix8(vld1q_u16(bins));
    int offset=0, subtotal=vgetq_lane_u16(prefix,7);
    if (*rank>=subtotal) {
        *rank-=subtotal;
        offset=8;
        prefix=prefix8(vld1q_u16(bins+8));
    }
    uint16x8_t below=vcleq_u16(prefix,vdupq_n_u16(*rank));
    unsigned pos=vaddvq_u16(vshrq_n_u16(below,15));
    uint16_t before=vmaxvq_u16(vandq_u16(below,prefix));
    *rank-=before;
    return offset+pos;
#else
    int j=0;
    while (j<15 && *rank>=bins[j]) { *rank-=bins[j]; ++j; }
    return j;
#endif
}
static inline unsigned select_at(const Tree *t,int rank,int bits) {
    unsigned b=0;
    if (bits>12) b=descend(t->top,&rank);
    if (bits>8) b=b*16+descend(t->high+b*16,&rank);
    if (bits>4) b=b*16+descend(t->mid+b*16,&rank);
    return b*16+descend(t->bins+b*16,&rank);
}
typedef struct {int first,end;} Edge;
static inline __attribute__((always_inline)) void sweep(const uint16_t *pad,int pw,int oh,int ow,const Edge *edges,int ns,
                  const int *ranks,int nr,int bytes,const uint16_t *decode,int bits,void *dst,Tree *t) {
    for(int y=0;y<oh;++y) {
        memset(t->bins,0,(size_t)(1u<<bits)*sizeof(uint16_t));
        memset(t->mid,0,(size_t)(1u<<(bits-4))*sizeof(uint16_t));
        if(bits>8) memset(t->high,0,(size_t)(1u<<(bits-8))*sizeof(uint16_t));
        if(bits>12) memset(t->top,0,sizeof(t->top));
        const uint16_t *row=pad+(size_t)y*pw;
        for(int j=0;j<ns;++j) for(int k=edges[j].first;k<edges[j].end;++k)
            update(t,row[k],1,bits);
        for(int x=0;x<ow;++x) {
            for(int i=0;i<nr;++i) {
                unsigned v=select_at(t,ranks[i],bits);
                if(decode) v=decode[v];
                size_t k=((size_t)i*oh+y)*ow+x;
                if(bytes==1) ((uint8_t*)dst)[k]=v;
                else ((uint16_t*)dst)[k]=v;
            }
            if(x+1==ow) break;
            for(int j=0;j<ns;++j) {
                update(t,row[edges[j].first],-1,bits);
                update(t,row[edges[j].end],1,bits);
            }
            ++row;
        }
    }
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
/* A 3x3 median does not need a histogram. Sixteen overlapping windows
   share one three-row strip; the scalar tail uses the same sorting network. */
static int byte_median3(const char *src,int h,int w,ptrdiff_t sy,ptrdiff_t sx,
                        int oy,int ox,int nearest,int y0,int x0,int oh,int ow,uint8_t *out) {
    size_t stride=(size_t)ow+2;
    uint8_t *strip=malloc(3*stride);
    if (!strip) return 0;
    for(int n=0;n<oh+2;n++) {
        const uint8_t *row=(const uint8_t*)src+sy*border(y0+n-1-oy,h,nearest);
        uint8_t *slot=strip+(n%3)*stride;
        int start=x0-1-ox;
        int l=0;
        while(l<ow+2 && start+l<0) { slot[l]=row[sx*border(start+l,w,nearest)]; l++; }
        int end=w-start;
        if(end>ow+2) end=ow+2;
        if(l<end && sx==1) { memcpy(slot+l,row+(start+l),end-l); l=end; }
        while(l<ow+2) {slot[l]=row[sx*border(start+l,w,nearest)];l++;}
        if(n<2) continue;
        const uint8_t *rows[3]={strip+((n-2)%3)*stride,strip+((n-1)%3)*stride,slot};
        int x=0;
#if defined(__aarch64__)
        for(;x+16<=ow;x+=16) {
            uint8x16_t a[9];
            for(int j=0;j<9;j++) a[j]=vld1q_u8(rows[j/3]+x+j%3);
#define VX(i,j) do {uint8x16_t v=a[i];a[i]=vminq_u8(v,a[j]);a[j]=vmaxq_u8(v,a[j]);} while(0)
            VX(1,2);VX(4,5);VX(7,8);VX(0,1);VX(3,4);VX(6,7);VX(1,2);VX(4,5);VX(7,8);
            VX(0,3);VX(5,8);VX(4,7);VX(3,6);VX(1,4);VX(2,5);VX(4,7);VX(4,2);VX(6,4);VX(4,2);
#undef VX
            vst1q_u8(out+(n-2)*ow+x,a[4]);
        }
#endif
        for(;x<ow;x++) {
            uint16_t a[9];
            for(int j=0;j<9;j++) a[j]=rows[j/3][x+j%3];
            out[(n-2)*ow+x]=median9(a);
        }
    }
    free(strip);return 1;
}
/* The caller validates sizes/ranks. Plane-major packed output; byte strides
   describe the input even for flipped or subsampled arrays. */
int rank_kernel(const char *src, int bytes, int h, int w, ptrdiff_t sy, ptrdiff_t sx,
                const uint8_t *mask, int mh, int mw, int oy, int ox, int nearest,
                int y0, int x0, int oh, int ow, const int *ranks, int nr, void *dst) {
    if(bytes==1 && mh==3 && mw==3 && nr==1 && ranks[0]==4) {
        int full=1;
        for(int j=0;j<9;j++) full &= mask[j]!=0;
        if(full) return byte_median3(src,h,w,sy,sx,oy,ox,nearest,y0,x0,oh,ow,dst);
    }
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
    uint16_t originals[4096];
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
            if (try_compact && distinct<=4096) {
                uint64_t bit=UINT64_C(1)<<(value&63);
                if (!(presence[value>>6]&bit)) {
                    presence[value>>6]|=bit;
                    ++distinct;
                }
            }
        }
    }
    wide=maximum>255;
    int compact=wide && try_compact && distinct<=4096 && distinct*2<(unsigned)(ph*pw);
    if (compact) {
        uint16_t map[65536];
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
        maximum=distinct-1;
    }
    {
        Edge *edges=malloc((size_t)ns*sizeof(*edges));
        if(!edges) { free(t);free(xs);free(spans);free(pad);return 0; }
        for(int j=0;j<ns;++j) {
            const Span s=spans[j];
            edges[j]=(Edge){s.y*pw+s.left,s.y*pw+s.right};
        }
        const uint16_t *decode=compact?originals:NULL;
        if(maximum<16) sweep(pad,pw,oh,ow,edges,ns,ranks,nr,bytes,decode,4,dst,t);
        else if(maximum<256) sweep(pad,pw,oh,ow,edges,ns,ranks,nr,bytes,decode,8,dst,t);
        else if(maximum<4096) sweep(pad,pw,oh,ow,edges,ns,ranks,nr,bytes,decode,12,dst,t);
        else sweep(pad,pw,oh,ow,edges,ns,ranks,nr,bytes,decode,16,dst,t);
        free(edges);
    }
    free(t); free(xs); free(spans); free(pad);
    return 1;
}
