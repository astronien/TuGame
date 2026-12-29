/* _tuimg.so: what the small PIL module of the on-device runtime (site/PIL) needs in C: JPEG / PNG decoding (stb_image, public domain / MIT) and separable resampling. Loaded with ctypes. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_JPEG
#define STBI_ONLY_PNG
#define STBI_NO_STDIO
#define STBI_NO_THREAD_LOCALS   /* no ELF TLS: the Android linker takes it only from 10 on */
#define STBI_NO_HDR
#define STBI_NO_LINEAR
#define STBI_MAX_DIMENSIONS 16384
#include "stb_image.h"
#define API __attribute__((visibility("default")))

API unsigned char *tuimg_load(const unsigned char *d, int n, int *w, int *h, int *c) {   /* c: 1, 3 or 4 channels, as the file has (2 becomes 4) */
    if (!stbi_info_from_memory(d, n, w, h, c)) return NULL;
    int want = *c == 2 ? 4 : *c, got;
    unsigned char *p = stbi_load_from_memory(d, n, w, h, &got, want);
    *c = want; return p;
}
API void tuimg_free(void *p) { stbi_image_free(p); }

static double kernel(int k, double x, double r) {   /* 0 box, 1 bilinear, 2 bicubic, 3 lanczos 3, 4 gaussian of deviation r */
    x = fabs(x);
    if (k == 0) return x <= 0.5;
    if (k == 1) return x < 1 ? 1 - x : 0;
    if (k == 2) return x < 1 ? (1.5 * x - 2.5) * x * x + 1 : x < 2 ? ((-0.5 * x + 2.5) * x - 4) * x + 2 : 0;
    if (k == 3) return x < 1e-8 ? 1 : x < 3 ? 3 * sin(M_PI * x) * sin(M_PI * x / 3) / (M_PI * M_PI * x * x) : 0;
    return exp(-x * x / (2 * r * r));
}

static int pass(const float *in, int n, int stride, int lines, int line, int c, float *out, int m, int ostride, int oline, int k, double r) {
    double scale = k == 4 ? 1 : (double)n / m, f = scale > 1 ? scale : 1, sup = (k == 0 ? 0.5 : k == 4 ? 3 * r : k) * f;
    float *w = malloc(sizeof *w * (size_t)(2 * (int)ceil(sup) + 3));
    if (!w) return 0;
    for (int i = 0; i < m; i++) {
        double mid = (i + 0.5) * scale - 0.5, sum = 0;
        int a = (int)ceil(mid - sup), b = (int)floor(mid + sup);
        for (int j = a; j <= b; j++) sum += w[j - a] = (float)kernel(k, (j - mid) / f, r);
        if (sum == 0) { a = b = (int)(mid + 0.5); w[0] = 1; sum = 1; }
        for (int l = 0; l < lines; l++) for (int ch = 0; ch < c; ch++) {
            float s = 0;
            for (int j = a; j <= b; j++) s += w[j - a] * in[(size_t)l * line + (size_t)(j < 0 ? 0 : j >= n ? n - 1 : j) * stride + ch];
            out[(size_t)l * oline + (size_t)i * ostride + ch] = (float)(s / sum);
        }
    }
    free(w); return 1;
}

API int tuimg_scale(const unsigned char *in, int w, int h, int c, unsigned char *out, int ow, int oh, int k, double r) {   /* the edge pixels go on outside the picture */
    size_t n = (size_t)w * h * c, m = (size_t)ow * h * c, o = (size_t)ow * oh * c;
    float *a = malloc(n * sizeof *a), *b = malloc(m * sizeof *b), *d = malloc(o * sizeof *d);
    int ok = a && b && d;
    if (ok) {
        for (size_t i = 0; i < n; i++) a[i] = in[i];
        if (c == 4) for (size_t i = 0; i < n; i += 4) for (int j = 0; j < 3; j++) a[i + j] *= a[i + 3] / 255;   /* a clear pixel's colour does not count */
        ok = pass(a, w, c, h, w * c, c, b, ow, c, ow * c, k, r) && pass(b, h, ow * c, ow, c, c, d, oh, ow * c, c, k, r);
    }
    if (ok) {
        if (c == 4) for (size_t i = 0; i < o; i += 4) for (int j = 0; j < 3; j++) d[i + j] = d[i + 3] > 0.25f ? d[i + j] * 255 / d[i + 3] : 0;
        for (size_t i = 0; i < o; i++) out[i] = d[i] <= 0 ? 0 : d[i] >= 255 ? 255 : (unsigned char)(d[i] + 0.5f);
    }
    free(a); free(b); free(d); return ok;
}
