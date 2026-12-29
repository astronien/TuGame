// ตัวรันแกน libretro ในแอป: ภาพ (EGL/GLES3) เสียง (AAudio) จังหวะเฟรม (AChoreographer) เซฟ และสูตร
//
// ทุกอย่างของแกนทำในเธรดเดียว (loop) คำสั่งจาก Kotlin ถูกส่งเข้าคิวแล้วรอผล ยกเว้นปุ่มซึ่งเป็นค่า atomic
// อ่านปุ่มทันทีก่อนคำนวณเฟรม แล้ววาดและส่งขึ้นจอในรอบ vsync เดียวกัน จึงไม่มีเฟรมค้างในคิวเหมือนการรอ swap
// เสียงถูกปรับความเร็วไม่เกิน 0.5% ให้พอดีกับจอ (GBA 59.73 เฟรม จอ 60) จึงไม่ต้องข้ามหรือซ้ำเฟรม
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <aaudio/AAudio.h>
#include <android/choreographer.h>
#include <android/log.h>
#include <android/looper.h>
#include <android/native_window_jni.h>
#include <dlfcn.h>
#include <jni.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "cheat.h"
#include "libretro.h"

#define LOG(...) __android_log_print(ANDROID_LOG_INFO, "TuGameEmu", __VA_ARGS__)

static int64_t now_ns() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000LL + t.tv_nsec; }

static void corelog(retro_log_level l, const char *f, ...) { if (l < RETRO_LOG_WARN) return; va_list a; va_start(a, f); __android_log_vprint(ANDROID_LOG_WARN, "TuGameCore", f, a); va_end(a); }

// ---------- เสียง ----------

/** วงแหวนเสียงสเตอริโอ เขียนจากเธรดของแกน อ่านจากเธรดเสียงของระบบ */
struct Ring {
    static constexpr uint32_t N = 1 << 14;
    int16_t d[N * 2]; std::atomic<uint32_t> w{0}, r{0};
    uint32_t fill() const { return w.load(std::memory_order_acquire) - r.load(std::memory_order_acquire); }
    void put(const int16_t *s, uint32_t n) {
        uint32_t at = w.load(std::memory_order_relaxed); n = std::min(n, N - 1 - (at - r.load(std::memory_order_acquire)));
        for (uint32_t i = 0; i < n; i++) { uint32_t k = ((at + i) & (N - 1)) * 2; d[k] = s ? s[i * 2] : 0; d[k + 1] = s ? s[i * 2 + 1] : 0; }
        w.store(at + n, std::memory_order_release);
    }
    uint32_t get(int16_t *o, uint32_t n) {
        uint32_t at = r.load(std::memory_order_relaxed); n = std::min(n, w.load(std::memory_order_acquire) - at);
        for (uint32_t i = 0; i < n; i++) { uint32_t k = ((at + i) & (N - 1)) * 2; o[i * 2] = d[k]; o[i * 2 + 1] = d[k + 1]; }
        r.store(at + n, std::memory_order_release); return n;
    }
};

/** แปลงอัตราเสียงด้วย windowed sinc 16 จุด */
struct Sinc {
    static constexpr int T = 16, P = 256;
    float k[P + 1][T]; std::vector<float> l, r; double pos = 0;
    Sinc() {
        auto i0 = [](double x) { double s = 1, t = 1; for (int i = 1; i < 24; i++) { t *= (x / 2 / i) * (x / 2 / i); s += t; } return s; };
        const double beta = 7.0, cut = 0.93;
        for (int p = 0; p <= P; p++) { double sum = 0;
            for (int t = 0; t < T; t++) { double x = t - (T / 2 - 1) - p / (double)P, a = x / (T / 2.0), win = std::abs(a) < 1 ? i0(beta * std::sqrt(1 - a * a)) / i0(beta) : 0;
                double v = (x == 0 ? cut : std::sin(M_PI * x * cut) / (M_PI * x)) * win; k[p][t] = (float)v; sum += v; }
            for (int t = 0; t < T; t++) k[p][t] /= (float)sum; }
        clear();
    }
    void clear() { l.assign(T, 0); r.assign(T, 0); pos = 0; }
    void push(const int16_t *s, size_t n) { for (size_t i = 0; i < n; i++) { l.push_back(s[i * 2]); r.push_back(s[i * 2 + 1]); } }
    /** @param step จำนวนตัวอย่างขาเข้าต่อหนึ่งตัวอย่างขาออก */
    void pull(double step, std::vector<int16_t> &out) {
        while ((size_t)pos + T <= l.size()) {
            size_t i = (size_t)pos; float f = (float)(pos - i) * P; int p = (int)f; f -= p; const float *a = k[p], *b = k[p + 1], *x = &l[i], *y = &r[i]; float sl = 0, sr = 0;
            for (int t = 0; t < T; t++) { float c = a[t] + (b[t] - a[t]) * f; sl += x[t] * c; sr += y[t] * c; }
            out.push_back((int16_t)std::clamp(sl, -32768.f, 32767.f)); out.push_back((int16_t)std::clamp(sr, -32768.f, 32767.f)); pos += step;
        }
        size_t used = std::min((size_t)pos, l.size()); l.erase(l.begin(), l.begin() + used); r.erase(r.begin(), r.begin() + used); pos -= used;
    }
};

struct Audio {
    AAudioStream *s = nullptr; Ring ring; Sinc sinc; std::vector<int16_t> out;
    int rate = 48000, burst = 0; std::atomic<int> under{0}; std::atomic<bool> lost{false}, live{false}; int16_t last[2] = {0, 0}; float gain = 0;
    double target = 0, lean = 0; int seen = 0;

    static aaudio_data_callback_result_t cb(AAudioStream *, void *u, void *data, int32_t n) {
        Audio *a = (Audio *)u; int16_t *o = (int16_t *)data; bool on = a->live.load(std::memory_order_relaxed);
        uint32_t got = on ? a->ring.get(o, n) : 0;
        if (got) { a->last[0] = o[got * 2 - 2]; a->last[1] = o[got * 2 - 1]; }
        if (on && got < (uint32_t)n) a->under.fetch_add(1, std::memory_order_relaxed);
        // เสียงขาดหรือหยุดเกม ให้จางลงแทนการตัดทันที ไม่งั้นมีเสียงแป๊ก
        for (int i = (int)got; i < n; i++) { a->last[0] = (int16_t)(a->last[0] * 0.985f); a->last[1] = (int16_t)(a->last[1] * 0.985f); o[i * 2] = a->last[0]; o[i * 2 + 1] = a->last[1]; }
        const float want = on ? 1.f : 0.f, d = 1.f / 480;
        if (a->gain != 1.f) for (int i = 0; i < (int)got; i++) { a->gain = std::min(1.f, a->gain + d); o[i * 2] = (int16_t)(o[i * 2] * a->gain); o[i * 2 + 1] = (int16_t)(o[i * 2 + 1] * a->gain); }
        if (want == 0) a->gain = 0;
        return AAUDIO_CALLBACK_RESULT_CONTINUE;
    }
    static void err(AAudioStream *, void *u, aaudio_result_t) { ((Audio *)u)->lost = true; }

    void open() {
        AAudioStreamBuilder *b; if (AAudio_createStreamBuilder(&b) != AAUDIO_OK) return;
        AAudioStreamBuilder_setPerformanceMode(b, AAUDIO_PERFORMANCE_MODE_LOW_LATENCY); AAudioStreamBuilder_setSharingMode(b, AAUDIO_SHARING_MODE_EXCLUSIVE);
        AAudioStreamBuilder_setFormat(b, AAUDIO_FORMAT_PCM_I16); AAudioStreamBuilder_setChannelCount(b, 2); AAudioStreamBuilder_setUsage(b, AAUDIO_USAGE_GAME);
        AAudioStreamBuilder_setDataCallback(b, cb, this); AAudioStreamBuilder_setErrorCallback(b, err, this);
        aaudio_result_t e = AAudioStreamBuilder_openStream(b, &s); AAudioStreamBuilder_delete(b);
        if (e != AAUDIO_OK) { LOG("เปิดเสียงไม่ได้ %s", AAudio_convertResultToText(e)); s = nullptr; return; }
        rate = AAudioStream_getSampleRate(s); burst = AAudioStream_getFramesPerBurst(s); AAudioStream_setBufferSizeInFrames(s, burst * 2);
        target = std::max(burst * 2.0, rate * 0.008) + rate / 60.0 * 0.5;
        LOG("เสียง %d Hz burst %d %s %s", rate, burst, AAudioStream_getSharingMode(s) == AAUDIO_SHARING_MODE_EXCLUSIVE ? "exclusive" : "shared", AAudioStream_getPerformanceMode(s) == AAUDIO_PERFORMANCE_MODE_LOW_LATENCY ? "low" : "normal");
        AAudioStream_requestStart(s);
    }
    void close() { live = false; if (s) { AAudioStream_requestStop(s); AAudioStream_close(s); s = nullptr; } }
    void hush() { live = false; ring.r = ring.w.load(); sinc.clear(); lean = 0; }
    void go() { if (!s) return; ring.r = ring.w.load(); sinc.clear(); ring.put(nullptr, (uint32_t)(target + rate / 60.0)); seen = under; live = true; }

    /** เสียงของหนึ่งเฟรม @param in อัตราของแกนเมื่อเล่นตามจังหวะจอ @param speed เร่งกี่เท่า */
    void feed(const int16_t *p, size_t n, double in, int speed) {
        if (!s || !n) return;
        // เสียงขาดบ่อย เผื่อเพิ่มทีละนิด
        if (int u = under; u != seen) { seen = u; target = std::min(target + rate * 0.002, rate * 0.05); }
        double off = std::clamp(((double)ring.fill() - target) / target, -1.0, 1.0); lean += (off - lean) * 0.08;
        sinc.push(p, n); out.clear(); sinc.pull(in / rate * speed * (1 + 0.005 * lean), out);
        ring.put(out.data(), (uint32_t)(out.size() / 2));
    }
    double latency() { // เวลาตั้งแต่เขียนลงวงแหวนจนออกลำโพง (มิลลิวินาที)
        int64_t f, t; if (!s || AAudioStream_getTimestamp(s, CLOCK_MONOTONIC, &f, &t) != AAUDIO_OK) return -1;
        double hw = (AAudioStream_getFramesWritten(s) - f) * 1000.0 / rate - (now_ns() - t) / 1e6; return hw + ring.fill() * 1000.0 / rate;
    }
};

// ---------- ตัวแกน ----------

struct Core {
    void *h = nullptr;
#define F(n) decltype(&retro_##n) n = nullptr;
#define ALL F(init) F(deinit) F(api_version) F(get_system_info) F(get_system_av_info) F(set_environment) F(set_video_refresh) F(set_audio_sample) F(set_audio_sample_batch) \
    F(set_input_poll) F(set_input_state) F(set_controller_port_device) F(reset) F(run) F(serialize_size) F(serialize) F(unserialize) F(cheat_reset) F(cheat_set) F(load_game) F(unload_game) \
    F(get_memory_data) F(get_memory_size)
    ALL
#undef F
    bool load(const char *path) {
        h = dlopen(path, RTLD_NOW | RTLD_LOCAL); if (!h) { LOG("dlopen %s", dlerror()); return false; }
#define F(n) if (!(n = (decltype(n))dlsym(h, "retro_" #n))) { LOG("ไม่มี retro_" #n); return false; }
        ALL
#undef F
        return true;
    }
};

// ปุ่มอยู่นอก Emu เพราะเธรดหน้าจอเขียนได้ทุกเมื่อ แม้ตอนที่กำลังปิดเกม
static std::atomic<uint32_t> pads[4], hits[4], sticks[4][2]; // hits = ปุ่มที่เพิ่งกด แตะเร็วแค่ไหนเกมก็เห็นอย่างน้อย 3 เฟรม เกม 30 fps อ่านปุ่มเฟรมเว้นเฟรม

struct Emu; static Emu *E;

struct Emu {
    Core c; Audio audio; std::map<std::string, std::string> opt; std::string sys, save; bool opened = false, dirty = false;
    retro_system_av_info av{}; retro_pixel_format fmt = RETRO_PIXEL_FORMAT_0RGB1555;
    std::vector<uint8_t> rom; std::string rompath;
    // ภาพล่าสุดของแกน
    std::vector<uint8_t> px; unsigned fw = 0, fh = 0; bool fresh = false; std::mutex pxlock;
    std::vector<int16_t> snd;
    // จอย
    uint32_t pad[4]{}, stick[4][2]{}, tap[4][2]{};
    // วาด
    EGLDisplay dpy = EGL_NO_DISPLAY; EGLContext ctx = EGL_NO_CONTEXT; EGLSurface surf = EGL_NO_SURFACE; EGLConfig cfg{}; ANativeWindow *win = nullptr; int sw = 0, sh = 0;
    GLuint prog = 0, tex = 0, vao = 0; GLint uTurn = -1, uRect = -1, uSrc = -1, uScale = -1, uFilter = -1, uMap = -1; unsigned tw = 0, th = 0; retro_pixel_format tf = RETRO_PIXEL_FORMAT_UNKNOWN;
    int fit = 0, filter = 0, turn = 0;
    // แกนที่วาดด้วย GPU เอง (Saturn) มี context ของตัวเองที่ใช้ภาพร่วมกัน สถานะ GL ของแกนกับของแอปจึงไม่ปนกัน
    retro_hw_render_callback hw{}; bool gl = false, ready = false; EGLContext gctx = EGL_NO_CONTEXT; GLuint fbo = 0, ftex = 0, frb = 0; unsigned mw = 0, mh = 0;
    void canvas() { // เรียกเมื่อ gctx เป็น context ปัจจุบัน
        unsigned w = std::max(av.geometry.max_width, av.geometry.base_width), h = std::max(av.geometry.max_height, av.geometry.base_height); if (fbo && w <= mw && h <= mh) return;
        if (!fbo) { glGenFramebuffers(1, &fbo); glGenTextures(1, &ftex); glGenRenderbuffers(1, &frb); } mw = std::max(mw, w); mh = std::max(mh, h);
        glBindTexture(GL_TEXTURE_2D, ftex); glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, mw, mh, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo); glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, ftex, 0);
        if (hw.depth || hw.stencil) { glBindRenderbuffer(GL_RENDERBUFFER, frb); glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, mw, mh); glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, frb); }
        if (GLenum e = glCheckFramebufferStatus(GL_FRAMEBUFFER); e != GL_FRAMEBUFFER_COMPLETE) LOG("framebuffer %x", e);
        glViewport(0, 0, mw, mh); glClearColor(0, 0, 0, 1); glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT); LOG("ผืนวาดของแกน %ux%u", mw, mh);
    }
    int deep = 0;
    /** ทุกคำสั่งของแกนต้องอยู่ในนี้ ไม่มีผลกับแกนที่วาดเอง */
    struct In { Emu &e; In(Emu &x) : e(x) { if (e.gl && !e.deep++) eglMakeCurrent(e.dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, e.gctx); } ~In() { if (e.gl && !--e.deep) eglMakeCurrent(e.dpy, e.surf, e.surf, e.ctx); } };
    bool ask(retro_hw_render_callback *h) {
        auto t = h->context_type; if (t != RETRO_HW_CONTEXT_OPENGLES2 && t != RETRO_HW_CONTEXT_OPENGLES3 && !(t == RETRO_HW_CONTEXT_OPENGLES_VERSION && h->version_major == 3)) return false;
        if (!egl()) return false; const EGLint c3[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE}; if (gctx == EGL_NO_CONTEXT) gctx = eglCreateContext(dpy, cfg, ctx, c3); if (gctx == EGL_NO_CONTEXT) { LOG("สร้าง context ให้แกนไม่ได้ %x", eglGetError()); return false; }
        h->get_current_framebuffer = [] { return (uintptr_t)::E->fbo; }; h->get_proc_address = [](const char *n) { return (retro_proc_address_t)eglGetProcAddress(n); }; hw = *h; gl = true; return true;
    }
    // จังหวะ
    AChoreographer *cho = nullptr; bool running = false, posted = false; int fast = 1; double refresh = 60; int64_t lastv = 0, count = 0; double due = 0; bool locked = true; int every = 1;
    Cheats cheats;
    // เซฟในเกม
    std::vector<uint8_t> shadow; std::mutex slock; std::atomic<int64_t> stick_{0}; int64_t nextSram = 0;
    // ตัววัด
    PFNEGLGETNEXTFRAMEIDANDROIDPROC nextId = nullptr; PFNEGLGETFRAMETIMESTAMPSANDROIDPROC stamps = nullptr; struct Shot { EGLuint64KHR id; int64_t poll; }; std::deque<Shot> shots;
    // หลังสะดุดครั้งหนึ่ง ภาพจะค้างในคิวเพิ่มหนึ่งใบไปตลอดและช้าลงหนึ่งรอบจอ เว้นหนึ่งรอบเพื่อระบายคิว ถ้าไม่ช่วยก็ลองห่างขึ้น
    double lagNow = 0, lagBest = 0; int lagSeen = 0; int64_t dryAt = 0; double dryGap = 1e9; bool dried = false;
    struct { int n = 0, late = 0, lagN = 0, miss = 0; double lag = 0, lagMax = 0, cpu = 0, cpuMax = 0, draw = 0; int64_t from = 0, prev = 0; int under = 0; } st; std::string report; std::mutex rlock;

    bool gone = false;
    // ---- เรียกกลับจากแกน ----
    bool env(unsigned cmd, void *d) {
        switch (cmd) {
        case RETRO_ENVIRONMENT_GET_CAN_DUPE: *(bool *)d = true; return true;
        case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: fmt = *(retro_pixel_format *)d; return fmt <= RETRO_PIXEL_FORMAT_RGB565;
        case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: *(const char **)d = sys.c_str(); return true;
        case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)d = save.c_str(); return true;
        case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((retro_log_callback *)d)->log = corelog; return true;
        case RETRO_ENVIRONMENT_SET_VARIABLES: // "คำอธิบาย; ค่าเริ่มต้น|ค่าอื่น"
            for (auto *v = (const retro_variable *)d; v && v->key; v++) if (v->value && !opt.count(v->key)) { std::string s = v->value; auto p = s.find("; "); if (p == s.npos) continue; s = s.substr(p + 2); opt[v->key] = s.substr(0, s.find('|')); }
            return true;
        case RETRO_ENVIRONMENT_GET_VARIABLE: { auto *v = (retro_variable *)d; auto i = opt.find(v->key ? v->key : ""); v->value = i == opt.end() ? nullptr : i->second.c_str(); return v->value != nullptr; }
        case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)d = dirty; dirty = false; return true;
        case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS: return true;
        case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE: *(int *)d = 3; return true;
        case RETRO_ENVIRONMENT_SHUTDOWN: gone = true; return true; // แกนบอกว่าเล่นต่อไม่ได้ ใช้ตอนเปิดเกมเท่านั้น
        case RETRO_ENVIRONMENT_GET_FASTFORWARDING: *(bool *)d = fast > 1; return true;
        case RETRO_ENVIRONMENT_GET_LANGUAGE: *(unsigned *)d = RETRO_LANGUAGE_ENGLISH; return true;
        case RETRO_ENVIRONMENT_SET_ROTATION: turn = *(const unsigned *)d & 3; return true;
        case RETRO_ENVIRONMENT_SET_HW_RENDER: return ask((retro_hw_render_callback *)d);
        case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO: av = *(retro_system_av_info *)d; if (ready) canvas(); pace(); return true;
        case RETRO_ENVIRONMENT_SET_GEOMETRY: { auto g = ((retro_system_av_info *)d)->geometry; av.geometry.base_width = g.base_width; av.geometry.base_height = g.base_height; av.geometry.aspect_ratio = g.aspect_ratio; return true; }
        case RETRO_ENVIRONMENT_SET_MEMORY_MAPS: cheats.maps((const retro_memory_map *)d); return true;
        case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS: case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL: case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS: case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO: return true;
        default: return false;
        }
    }
    void video(const void *d, unsigned w, unsigned h, size_t pitch) {
        if (!d || !w || !h) return;
        if (d == RETRO_HW_FRAME_BUFFER_VALID) { fw = std::min(w, mw); fh = std::min(h, mh); return; }
        std::lock_guard<std::mutex> g(pxlock); size_t row = w * (fmt == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2); px.resize(row * h); fw = w; fh = h; fresh = true;
        for (unsigned y = 0; y < h; y++) memcpy(&px[y * row], (const uint8_t *)d + y * pitch, row);
        if (fmt == RETRO_PIXEL_FORMAT_0RGB1555) { auto *p = (uint16_t *)px.data(); for (size_t i = 0; i < (size_t)w * h; i++) p[i] = (uint16_t)((p[i] & 0x7fe0) << 1 | (p[i] >> 4 & 0x20) | (p[i] & 0x1f)); }
    }
    int16_t input(unsigned port, unsigned dev, unsigned idx, unsigned id) const {
        if (port > 3) return 0; dev &= RETRO_DEVICE_MASK;
        if (dev == RETRO_DEVICE_JOYPAD) return id == RETRO_DEVICE_ID_JOYPAD_MASK ? (int16_t)pad[port] : (pad[port] >> id) & 1;
        if (dev == RETRO_DEVICE_ANALOG && idx < 2) return (int16_t)(id ? stick[port][idx] >> 16 : stick[port][idx] & 0xffff);
        return 0;
    }

    // ---- EGL ----
    bool egl() {
        if (ctx != EGL_NO_CONTEXT) return true;
        dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY); if (!eglInitialize(dpy, nullptr, nullptr)) return false;
        const EGLint a[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE}; EGLint n = 0;
        if (!eglChooseConfig(dpy, a, &cfg, 1, &n) || !n) return false;
        const EGLint c3[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE}; ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, c3); if (ctx == EGL_NO_CONTEXT) return false;
        eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, ctx);
        nextId = (PFNEGLGETNEXTFRAMEIDANDROIDPROC)eglGetProcAddress("eglGetNextFrameIdANDROID"); stamps = (PFNEGLGETFRAMETIMESTAMPSANDROIDPROC)eglGetProcAddress("eglGetFrameTimestampsANDROID");
        auto sh1 = [](GLenum t, const char *s) { GLuint i = glCreateShader(t); glShaderSource(i, 1, &s, nullptr); glCompileShader(i); GLint ok; glGetShaderiv(i, GL_COMPILE_STATUS, &ok); if (!ok) { char b[512]; glGetShaderInfoLog(i, 512, nullptr, b); LOG("shader %s", b); } return i; };
        prog = glCreateProgram();
        glAttachShader(prog, sh1(GL_VERTEX_SHADER, "#version 300 es\nuniform vec4 uRect; uniform int uTurn; out vec2 v; void main(){ vec2 p=vec2(gl_VertexID&1,gl_VertexID>>1); v=uTurn==1?vec2(1.-p.y,p.x):uTurn==2?1.-p:uTurn==3?vec2(p.y,1.-p.x):p; vec2 q=uRect.xy+p*uRect.zw; gl_Position=vec4(q.x*2.-1.,1.-q.y*2.,0,1); }"));
        // คมแบบพิกเซลเท่ากันทุกจุดแม้ขยายไม่ลงตัว (sharp bilinear) 1 = เส้นกริดแบบจอเครื่องพกพา
        glAttachShader(prog, sh1(GL_FRAGMENT_SHADER, "#version 300 es\nprecision highp float; uniform sampler2D t; uniform vec2 uSrc,uScale; uniform vec4 uMap; uniform int uFilter; in vec2 v; out vec4 o;\n"
            "void main(){ vec2 p=v*uSrc, i=floor(p), f=p-i-.5, r=.5-.5/uScale; vec2 g=(f-clamp(f,-r,r))*uScale+.5; vec3 c=texture(t,uMap.xy+clamp(i+g,vec2(.5),uSrc-.5)/uSrc*uMap.zw).rgb;\n"
            " if(uFilter==1){ vec2 e=(.5-abs(f))*uScale; float k=clamp(min(e.x,e.y),0.,1.); c*=mix(.72,1.06,k); } o=vec4(c,1); }"));
        glLinkProgram(prog); uRect = glGetUniformLocation(prog, "uRect"); uTurn = glGetUniformLocation(prog, "uTurn"); uSrc = glGetUniformLocation(prog, "uSrc"); uScale = glGetUniformLocation(prog, "uScale"); uFilter = glGetUniformLocation(prog, "uFilter"); uMap = glGetUniformLocation(prog, "uMap");
        glGenVertexArrays(1, &vao); glGenTextures(1, &tex); return true;
    }
    void surface(ANativeWindow *w) {
        if (surf != EGL_NO_SURFACE) { eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, ctx); eglDestroySurface(dpy, surf); surf = EGL_NO_SURFACE; }
        if (win) ANativeWindow_release(win); win = w; shots.clear();
        if (!w || !egl()) return;
        surf = eglCreateWindowSurface(dpy, cfg, w, nullptr); if (surf == EGL_NO_SURFACE) { LOG("eglCreateWindowSurface %x", eglGetError()); return; }
        eglMakeCurrent(dpy, surf, surf, ctx); eglSwapInterval(dpy, 1); if (stamps) eglSurfaceAttrib(dpy, surf, EGL_TIMESTAMPS_ANDROID, EGL_TRUE);
        eglQuerySurface(dpy, surf, EGL_WIDTH, &sw); eglQuerySurface(dpy, surf, EGL_HEIGHT, &sh); draw(0); step();
    }
    /** กรอบภาพบนจอ x y กว้าง สูง */
    void rect(float *o) const {
        double a = av.geometry.aspect_ratio > 0 ? av.geometry.aspect_ratio : fw && fh ? (double)fw / fh : 1.5, w = sw, h = sh; int gw = turn & 1 ? fh : fw, gh = turn & 1 ? fw : fh; // บางแกนบอกสัดส่วนก่อนหมุน บางแกนบอกหลังหมุน ยึดตามรูปร่างของภาพที่เห็นจริง
        if ((turn & 1) && fw && fh && (gw > gh) != (a > 1)) a = 1 / a;
        if (fit != 2) { if (w / h > a) w = h * a; else h = w / a; }
        if (fit == 1 && fw && fh) { int k = std::max(1, std::min(sw / gw, sh / gh)); w = gw * k; h = gh * k; }
        w = std::round(w); h = std::round(h); o[0] = (float)std::floor((sw - w) / 2); o[1] = (float)std::floor((sh - h) / 2); o[2] = (float)w; o[3] = (float)h;
    }
    void draw(int64_t poll) {
        if (surf == EGL_NO_SURFACE) return;
        glViewport(0, 0, sw, sh); glClearColor(0, 0, 0, 1); glClear(GL_COLOR_BUFFER_BIT);
        if (fw && fh) {
            glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D, gl ? ftex : tex);
            if (fresh && !gl) { std::lock_guard<std::mutex> g(pxlock); bool x = fmt == RETRO_PIXEL_FORMAT_XRGB8888; glPixelStorei(GL_UNPACK_ALIGNMENT, x ? 4 : 2);
                if (tw != fw || th != fh || tf != fmt) { tw = fw; th = fh; tf = fmt; glTexImage2D(GL_TEXTURE_2D, 0, x ? GL_RGBA : GL_RGB, tw, th, 0, x ? GL_RGBA : GL_RGB, x ? GL_UNSIGNED_BYTE : GL_UNSIGNED_SHORT_5_6_5, px.data());
                    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
                    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_R, x ? GL_BLUE : GL_RED); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_B, x ? GL_RED : GL_BLUE); }
                else glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, tw, th, x ? GL_RGBA : GL_RGB, x ? GL_UNSIGNED_BYTE : GL_UNSIGNED_SHORT_5_6_5, px.data());
                fresh = false; }
            float r[4]; rect(r); glUseProgram(prog); glBindVertexArray(vao); glUniform4f(uRect, r[0] / sw, r[1] / sh, r[2] / sw, r[3] / sh); glUniform2f(uSrc, (float)fw, (float)fh); glUniform2f(uScale, std::max(1.f, r[turn & 1 ? 3 : 2] / fw), std::max(1.f, r[turn & 1 ? 2 : 3] / fh)); if (gl) { float x = (float)fw / mw, y = (float)fh / mh; if (hw.bottom_left_origin) glUniform4f(uMap, 0, y, x, -y); else glUniform4f(uMap, 0, 0, x, y); } else glUniform4f(uMap, 0, 0, 1, 1); glUniform1i(uFilter, filter); glUniform1i(uTurn, turn); glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        }
        if (poll && nextId && stamps) { EGLuint64KHR id; if (nextId(dpy, surf, &id)) shots.push_back({id, poll}); }
        eglSwapBuffers(dpy, surf);
    }

    // ---- จังหวะ ----
    void pace() {
        double fps = av.timing.fps > 1 ? av.timing.fps : 60; every = std::max(1, (int)std::lround(refresh / fps)); locked = std::abs(refresh / every / fps - 1) < 0.015; due = 0; lagBest = 0; lagSeen = 0;
        LOG("จอ %.2f Hz เกม %.4f fps %s ทุก %d vsync เสียง %.0f Hz", refresh, fps, locked ? "ตามจอ" : "ตามเวลา", every, av.timing.sample_rate);
    }
    static void vsync(int64_t t, void *u) { ((Emu *)u)->tick(t); }
    void step() { if (running && !posted && surf != EGL_NO_SURFACE) { posted = true; AChoreographer_postFrameCallback64(cho, vsync, this); } }
    void tick(int64_t t) {
        posted = false; if (!running || surf == EGL_NO_SURFACE) return; step();
        if (audio.lost.exchange(false)) { audio.close(); audio.open(); audio.go(); }
        double period = 1e9 / refresh; int64_t k = lastv ? std::max<int64_t>(1, llround((t - lastv) / period)) : 1; lastv = t; bool go;
        if (locked) { count += k; go = count >= every; if (go) count = count >= every * 2 ? 0 : count - every; }
        else { double fp = 1e9 / av.timing.fps; if (due == 0 || t - due > fp * 4) due = (double)t; go = t + period / 2 >= due; if (go) due += fp; }
        if (go) frame(t);
    }
    void frame(int64_t t) {
        int64_t a = now_ns(); for (int i = 0; i < 4; i++) { uint32_t h = hits[i].exchange(0); pad[i] = pads[i] | h | tap[i][0] | tap[i][1]; tap[i][1] = tap[i][0]; tap[i][0] = h; stick[i][0] = sticks[i][0]; stick[i][1] = sticks[i][1]; }
        snd.clear(); { In in(*this); for (int i = 0; i < fast; i++) { c.run(); cheats.poke(c); } }
        int64_t b = now_ns(); draw(a); int64_t d = now_ns();
        double in = av.timing.sample_rate * (locked ? refresh / every / av.timing.fps : 1); audio.feed(snd.data(), snd.size() / 2, in, fast);
        if (d > nextSram) { nextSram = d + 400000000; sram(); }
        // ตัววัด: เวลาที่ภาพขึ้นจอจริงของเฟรมก่อนๆ
        double cpu = (b - a) / 1e6; st.n++; st.cpu += cpu; st.cpuMax = std::max(st.cpuMax, cpu); st.draw += (d - b) / 1e6; if (!st.from) { st.from = d; st.under = audio.under; }
        while (shots.size() > 4) { EGLint n[] = {EGL_DISPLAY_PRESENT_TIME_ANDROID}; EGLnsecsANDROID v[1]; auto s = shots.front(); shots.pop_front();
            if (!stamps(dpy, surf, s.id, 1, n, v) || v[0] <= 0) { st.miss++; continue; }
            double lag = (v[0] - s.poll) / 1e6; st.lag += lag; st.lagN++; st.lagMax = std::max(st.lagMax, lag); lagNow = lagSeen++ ? lagNow + (lag - lagNow) * 0.1 : lag; if (st.prev && (v[0] - st.prev) * refresh / 1e9 > every + 0.5) st.late++; st.prev = v[0]; }
        if (lagSeen > 40) {
            double p = 1000 / refresh; if (dried) { dried = false; dryGap = lagNow < lagBest + p * 0.6 ? 1e9 : std::min(dryGap * 4, 60e9); }
            lagBest = lagBest == 0 ? lagNow : std::min(lagBest * 1.0005, lagNow);
            if (locked && lagNow > lagBest + p * 0.6 && d - dryAt > dryGap) { dryAt = d; count--; dried = true; lagSeen = 0; shots.clear(); LOG("ระบายคิวภาพ %.1f -> %.1f", lagNow, lagBest); }
        }
        if (d - st.from > 5000000000LL) { char s[400]; double sec = (d - st.from) / 1e9;
            snprintf(s, sizeof s, "fps %.2f สะดุด %d ปุ่มถึงจอ %.1f ms (สูงสุด %.1f) แกน %.2f ms (สูงสุด %.2f) วาด %.2f ms เสียงช้า %.1f ms ขาด %d ปรับ %.2f%% เป้า %.0f ไม่มีเวลา %d", st.n / sec, st.late, st.lagN ? st.lag / st.lagN : 0, st.lagMax, st.cpu / st.n, st.cpuMax, st.draw / st.n, audio.latency(), audio.under - st.under, audio.lean * 0.5, audio.target, st.miss);
            LOG("%s", s); { std::lock_guard<std::mutex> g(rlock); report = s; } int64_t p = st.prev; st = {}; st.prev = p; }
    }
    void sram() {
        size_t n = c.get_memory_size(RETRO_MEMORY_SAVE_RAM); auto *p = (const uint8_t *)c.get_memory_data(RETRO_MEMORY_SAVE_RAM); if (!n || !p) return;
        std::lock_guard<std::mutex> g(slock); if (shadow.size() == n && !memcmp(shadow.data(), p, n)) return;
        shadow.assign(p, p + n); stick_++;
    }
    void run(bool on) {
        if (on == running || !opened) return; running = on; lastv = 0; count = every; lagSeen = 0; due = 0; st = {}; shots.clear();
        if (on) { audio.go(); step(); } else { audio.hush(); sram(); }
    }
    void shut() {
        run(false); audio.close(); if (opened) { In in(*this); if (gl && hw.context_destroy) hw.context_destroy(); c.unload_game(); c.deinit(); opened = false; } surface(nullptr);
        if (gctx != EGL_NO_CONTEXT) { eglDestroyContext(dpy, gctx); gctx = EGL_NO_CONTEXT; gl = ready = false; }
        if (ctx != EGL_NO_CONTEXT) { eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT); eglDestroyContext(dpy, ctx); ctx = EGL_NO_CONTEXT; }
        if (c.h) { dlclose(c.h); c.h = nullptr; }
    }
};

// ---------- เธรดของแกน ----------

static std::mutex qlock; static std::condition_variable qdone; static std::deque<std::function<void()>> q; static ALooper *looper; static std::thread th; static bool quit;

static void loop() {
    pthread_setname_np(pthread_self(), "tugame-emu"); setpriority(PRIO_PROCESS, 0, -19);
    { std::lock_guard<std::mutex> g(qlock); looper = ALooper_prepare(0); ALooper_acquire(looper); E->cho = AChoreographer_getInstance(); } qdone.notify_all();
    while (true) {
        std::function<void()> f; { std::lock_guard<std::mutex> g(qlock); if (!q.empty()) { f = std::move(q.front()); q.pop_front(); } else if (quit) break; }
        if (f) { f(); continue; }
        ALooper_pollOnce(-1, nullptr, nullptr, nullptr);
    }
    std::lock_guard<std::mutex> g(qlock); ALooper_release(looper); looper = nullptr;
}
/** ทำงานในเธรดของแกนแล้วรอให้เสร็จ */
static bool on(const std::function<void()> &f) {
    bool done = false; std::unique_lock<std::mutex> g(qlock); if (!looper) return false;
    q.push_back([&] { f(); { std::lock_guard<std::mutex> k(qlock); done = true; } qdone.notify_all(); }); ALooper_wake(looper); qdone.wait(g, [&] { return done; }); return true;
}

static std::string str(JNIEnv *e, jstring s) { if (!s) return ""; const char *c = e->GetStringUTFChars(s, nullptr); std::string r = c; e->ReleaseStringUTFChars(s, c); return r; }
static std::vector<uint8_t> bytes(JNIEnv *e, jbyteArray a) { std::vector<uint8_t> v; if (a) { v.resize(e->GetArrayLength(a)); e->GetByteArrayRegion(a, 0, (jsize)v.size(), (jbyte *)v.data()); } return v; }
static jbyteArray array(JNIEnv *e, const std::vector<uint8_t> &v) { if (v.empty()) return nullptr; jbyteArray a = e->NewByteArray((jsize)v.size()); if (a) e->SetByteArrayRegion(a, 0, (jsize)v.size(), (const jbyte *)v.data()); return a; }
static bool restore(const std::vector<uint8_t> &v) { Emu::In in(*E); return !v.empty() && E->c.unserialize(v.data(), v.size()); }

/** คำสั่งจาก Kotlin มาได้จากหลายเธรด ทำทีละอย่าง เว้นปุ่มจอยที่ต้องไม่รอใคร */
static std::recursive_mutex api;
#define ONE std::lock_guard<std::recursive_mutex> one(api)
#define J(r, n) extern "C" JNIEXPORT r JNICALL Java_dev_tugame_Emu_##n

J(void, close)(JNIEnv *, jobject) {
    ONE; if (!E) return; on([] { E->shut(); }); { std::lock_guard<std::mutex> g(qlock); quit = true; if (looper) ALooper_wake(looper); } th.join(); delete E; E = nullptr;
}
/** คืน 0 = พร้อมเล่น 1 = พร้อมแต่จุดที่เล่นค้างใช้ไม่ได้ -1 = เปิดแกนไม่ได้ -2 = แกนไม่รับไฟล์เกม */
J(jint, open)(JNIEnv *e, jobject t, jstring core, jstring path, jbyteArray data, jstring sys, jstring save, jobjectArray opts, jbyteArray ram, jbyteArray state, jdouble hz) {
    ONE; Java_dev_tugame_Emu_close(e, t); for (int i = 0; i < 4; i++) { pads[i] = hits[i] = 0; sticks[i][0] = sticks[i][1] = 0; } E = new Emu; quit = false; E->sys = str(e, sys); E->save = str(e, save); E->rompath = str(e, path); E->rom = bytes(e, data); E->refresh = hz > 20 ? hz : 60;
    for (jsize i = 0; opts && i + 1 < e->GetArrayLength(opts); i += 2) E->opt[str(e, (jstring)e->GetObjectArrayElement(opts, i))] = str(e, (jstring)e->GetObjectArrayElement(opts, i + 1));
    std::string so = str(e, core); auto mem = bytes(e, ram), st = bytes(e, state); int r = -1;
    th = std::thread(loop); { std::unique_lock<std::mutex> g(qlock); qdone.wait(g, [] { return looper != nullptr; }); }
    on([&] {
        int64_t a = now_ns(); Core &c = E->c; if (!c.load(so.c_str())) return;
        c.set_environment([](unsigned k, void *d) { return E->env(k, d); }); c.set_video_refresh([](const void *d, unsigned w, unsigned h, size_t p) { E->video(d, w, h, p); });
        c.set_audio_sample([](int16_t l, int16_t r) { E->snd.push_back(l); E->snd.push_back(r); }); c.set_audio_sample_batch([](const int16_t *d, size_t n) { E->snd.insert(E->snd.end(), d, d + n * 2); return n; });
        c.set_input_poll([] {}); c.set_input_state([](unsigned p, unsigned d, unsigned i, unsigned k) { return E->input(p, d, i, k); });
        c.init(); retro_game_info g{E->rompath.c_str(), E->rom.empty() ? nullptr : E->rom.data(), E->rom.size(), nullptr};
        if (!c.load_game(&g)) { c.deinit(); r = -2; return; }
        E->opened = true; c.get_system_av_info(&E->av); Emu::In in(*E); if (E->gl) { E->canvas(); E->ready = true; if (E->hw.context_reset) E->hw.context_reset(); }
        if (E->gone) { r = -2; return; }
        for (unsigned i = 0; i < 2; i++) c.set_controller_port_device(i, RETRO_DEVICE_JOYPAD);
        if (!mem.empty()) { size_t n = c.get_memory_size(RETRO_MEMORY_SAVE_RAM); void *p = c.get_memory_data(RETRO_MEMORY_SAVE_RAM); if (p) memcpy(p, mem.data(), std::min(n, mem.size())); }
        r = 0; if (!st.empty()) { if (!restore(st)) { c.run(); if (!restore(st)) r = 1; } E->snd.clear(); }
        E->sram(); E->stick_ = 0; E->audio.open(); E->pace(); LOG("เปิดเกมใน %.1f ms ผล %d", (now_ns() - a) / 1e6, r);
    });
    if (r < 0) Java_dev_tugame_Emu_close(e, t); return r;
}
J(void, surface)(JNIEnv *e, jobject, jobject s, jdouble hz) { ONE; if (!E) return; ANativeWindow *w = s ? ANativeWindow_fromSurface(e, s) : nullptr; on([&] { if (hz > 20 && std::abs(hz - E->refresh) > 0.01) { E->refresh = hz; E->pace(); } E->surface(w); }); }
/** จอเปลี่ยนความถี่ */
J(void, rate)(JNIEnv *, jobject, jdouble hz) { ONE; if (E && hz > 20) on([&] { if (std::abs(hz - E->refresh) > 0.01) { E->refresh = hz; if (E->opened) E->pace(); } }); }
J(void, run)(JNIEnv *, jobject, jboolean x) { ONE; if (E) on([&] { E->run(x); }); }
J(void, pad)(JNIEnv *, jobject, jint port, jint bits, jint left, jint right) { if (port < 0 || port > 3) return; pads[port] = (uint32_t)bits; hits[port] |= (uint32_t)bits; sticks[port][0] = (uint32_t)left; sticks[port][1] = (uint32_t)right; }
J(void, fast)(JNIEnv *, jobject, jint n) { ONE; if (E) on([&] { E->fast = std::clamp((int)n, 1, 8); }); }
J(void, view)(JNIEnv *, jobject, jint fit, jint filter) { ONE; if (E) on([&] { E->fit = fit; E->filter = filter; if (!E->running) E->draw(0); }); }
J(jbyteArray, state)(JNIEnv *e, jobject) { ONE; std::vector<uint8_t> v; if (E) on([&] { if (!E->opened) return; Emu::In in(*E); v.resize(E->c.serialize_size()); if (v.empty() || !E->c.serialize(v.data(), v.size())) v.clear(); }); return array(e, v); }
J(jboolean, load)(JNIEnv *e, jobject, jbyteArray a) { ONE; auto v = bytes(e, a); bool ok = false; if (E) on([&] { ok = E->opened && restore(v); }); return ok; }
J(jbyteArray, ram)(JNIEnv *e, jobject) { ONE; if (!E) return nullptr; std::vector<uint8_t> v; { std::lock_guard<std::mutex> g(E->slock); v = E->shadow; } return array(e, v); }
/** จำนวนครั้งที่เซฟในเกมเปลี่ยนตั้งแต่เปิดเกม */
J(jlong, ramAt)(JNIEnv *, jobject) { ONE; return E ? (jlong)E->stick_ : 0; }
J(void, cheats)(JNIEnv *e, jobject, jobjectArray a, jintArray raw) { ONE; std::vector<std::string> v; for (jsize i = 0; a && i < e->GetArrayLength(a); i++) v.push_back(str(e, (jstring)e->GetObjectArrayElement(a, i))); std::vector<jint> w(raw ? e->GetArrayLength(raw) : 0); if (!w.empty()) e->GetIntArrayRegion(raw, 0, (jsize)w.size(), w.data());
    if (E) on([&] { if (!E->opened) return; Emu::In in(*E); E->cheats.set(E->c, v, w.data(), w.size()); }); }
J(void, reset)(JNIEnv *, jobject) { ONE; if (E) on([] { if (E->opened) { Emu::In in(*E); E->c.reset(); } }); }
/** ภาพล่าสุดของเกม [size] = กว้าง สูง กรอบบนจอ 4 ค่า และหมุนกี่ครั้ง (ครั้งละ 90 องศาทวนเข็ม) */
J(jintArray, shot)(JNIEnv *e, jobject, jintArray size) {
    ONE; if (!E) return nullptr; std::vector<jint> o; jint s[7] = {};
    on([&] { std::lock_guard<std::mutex> g(E->pxlock); if (!E->fw) return; s[0] = (jint)E->fw; s[1] = (jint)E->fh; float r[4]; E->rect(r); for (int i = 0; i < 4; i++) s[i + 2] = (jint)r[i]; s[6] = E->turn; size_t n = (size_t)E->fw * E->fh; o.resize(n);
        if (E->gl) { Emu::In in(*E); std::vector<uint32_t> v(n); glBindFramebuffer(GL_FRAMEBUFFER, E->fbo); glPixelStorei(GL_PACK_ALIGNMENT, 4); glPixelStorei(GL_PACK_ROW_LENGTH, 0); glReadPixels(0, 0, E->fw, E->fh, GL_RGBA, GL_UNSIGNED_BYTE, v.data());
            for (unsigned y = 0; y < E->fh; y++) for (unsigned x = 0; x < E->fw; x++) { uint32_t k = v[(size_t)(E->hw.bottom_left_origin ? E->fh - 1 - y : y) * E->fw + x]; o[(size_t)y * E->fw + x] = (jint)(0xff000000 | (k & 0xff) << 16 | (k & 0xff00) | (k >> 16 & 0xff)); } }
        else if (E->fmt == RETRO_PIXEL_FORMAT_XRGB8888) { auto *p = (const uint32_t *)E->px.data(); for (size_t i = 0; i < n; i++) o[i] = (jint)(p[i] | 0xff000000); }
        else { auto *p = (const uint16_t *)E->px.data(); for (size_t i = 0; i < n; i++) { uint32_t r5 = p[i] >> 11, g6 = p[i] >> 5 & 63, b5 = p[i] & 31; o[i] = (jint)(0xff000000 | (r5 << 3 | r5 >> 2) << 16 | (g6 << 2 | g6 >> 4) << 8 | (b5 << 3 | b5 >> 2)); } } });
    if (o.empty()) return nullptr; e->SetIntArrayRegion(size, 0, 7, s); jintArray a = e->NewIntArray((jsize)o.size()); e->SetIntArrayRegion(a, 0, (jsize)o.size(), o.data()); return a;
}
J(jstring, report)(JNIEnv *e, jobject) { ONE; if (!E) return nullptr; std::lock_guard<std::mutex> g(E->rlock); return e->NewStringUTF(E->report.c_str()); }
