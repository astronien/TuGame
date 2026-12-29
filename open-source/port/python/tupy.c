/* libtupy.so: the Python program of the on-device port (an executable in the APK's nativeLibraryDir; Android starts programs of an app only from there).
 *
 * The usual python command line (script, -c, -m, -I, -E, -u, -B, -X ...) over libpython3.14.so, with
 *   - the standard library and lib-dynload from $TUPY_HOME (a prefix: lib/python3.14/...), found again when a child was started without it (tupy_home);
 *   - sys.executable and sys._base_executable = this file's own absolute path, so subprocess.run([sys.executable, ...]) works;
 *   - UTF-8 mode, and no PYTHON* variable of the host read (the porter's PYTHONUTF8 / PYTHONIOENCODING ask for what is on already);
 *   - os.cpu_count() = $TUPY_CPU_COUNT, else $J, when set: every "one worker per cpu" default of the tools stays in the job's bound;
 *   - TUPY_HOME, TU_LIBDIR, LD_LIBRARY_PATH and LIBCAPSTONE_PATH put into the environment, which every child inherits;
 *   - signals as a shell gives them: a Java process hands its children blocked signals and ignored ones. SIGTERM ends the program.
 * A child started with a reduced environment still starts: libpython is found by DT_RUNPATH $ORIGIN, the other libraries are loaded here by path. */
#include <Python.h>
#include <dirent.h>
#include <dlfcn.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define LANDMARK "/lib/python3.14/os.pyc"   /* the runtime's library holds compiled modules only (tools/ondevice/build_python.sh) */

static char self[PATH_MAX], libdir[PATH_MAX], home[PATH_MAX];

static int is_home(const char *d) {
    char p[PATH_MAX + 32];
    if (!d || !*d) return 0;
    snprintf(p, sizeof p, "%s%s", d, LANDMARK);
    if (access(p, R_OK) == 0) return 1;
    p[strlen(p) - 1] = 0;   /* os.py: a plain library (a test on a computer) */
    return access(p, R_OK) == 0;
}

static int take(const char *d) {   /* d as the home, absolute, when it is one */
    char r[PATH_MAX];
    if (!is_home(d) || !realpath(d, r)) return 0;
    strcpy(home, r); return 1;
}

static void find_self(const char *argv0) {
    ssize_t n = readlink("/proc/self/exe", self, sizeof self - 1);
    self[n > 0 ? n : 0] = 0;
    char *b = strrchr(self, '/');
    if (!b || !strncmp(b, "/linker", 7)) {   /* started as `linker64 <this file>`: the kernel's program is the linker */
        if (!argv0 || !realpath(argv0, self)) snprintf(self, sizeof self, "%s", argv0 ? argv0 : "tupy");
    }
    snprintf(libdir, sizeof libdir, "%s", self);
    if ((b = strrchr(libdir, '/')) && b != libdir) *b = 0;
}

static int beside_script(int argc, char **argv) {   /* <port>/engine/ondevice/main.py -> <port>/py: up from every path on the command line */
    char d[PATH_MAX], p[PATH_MAX + 4];
    for (int i = 1; i < argc; i++) {
        if (!strchr(argv[i], '/') || !realpath(argv[i], d)) continue;
        for (char *b; (b = strrchr(d, '/')) && b != d; ) {
            *b = 0;
            snprintf(p, sizeof p, "%s/py", d);
            if (take(p)) return 1;
        }
    }
    return 0;
}

static int in_app_data(void) {   /* /data/app/~~x==/<package>-y==/lib/arm64 -> /data/user/<n>/<package>/files/port/<version>/py, the newest */
    char pkg[256], base[PATH_MAX], p[PATH_MAX + 300], best[sizeof p] = "";
    const char *lib = strstr(libdir, "/lib/"), *a = lib;
    if (!lib || strncmp(libdir, "/data/app/", 10)) return 0;
    while (a > libdir && a[-1] != '/') a--;
    const char *dash = memchr(a, '-', (size_t)(lib - a));
    if (!dash || dash - a >= (long)sizeof pkg) return 0;
    memcpy(pkg, a, (size_t)(dash - a)); pkg[dash - a] = 0;
    snprintf(base, sizeof base, "/data/user/%d/%s/files/port", (int)(getuid() / 100000), pkg);
    DIR *dir = opendir(base);
    if (!dir) return 0;
    long newest = -1; struct stat st;
    for (struct dirent *e; (e = readdir(dir)); ) {
        if (e->d_name[0] == '.') continue;
        snprintf(p, sizeof p, "%s/%s/py", base, e->d_name);
        if (is_home(p) && stat(p, &st) == 0 && (long)st.st_mtime > newest) { newest = (long)st.st_mtime; strcpy(best, p); }
    }
    closedir(dir);
    return take(best);
}

static int tupy_home(int argc, char **argv) {
    char p[PATH_MAX + 8];
    if (take(getenv("TUPY_HOME"))) return 1;
    snprintf(p, sizeof p, "%s/py", libdir); if (take(p)) return 1;      /* the test folder: libtupy.so beside py/ */
    snprintf(p, sizeof p, "%s/../py", libdir); if (take(p)) return 1;
    return beside_script(argc, argv) || in_app_data();
}

static int on_path(const char *list, const char *d) {
    size_t n = strlen(d);
    for (const char *s = list; s; s = strchr(s, ':')) { if (*s == ':') s++; if (!strncmp(s, d, n) && (s[n] == ':' || !s[n])) return 1; }
    return 0;
}

static void libraries(void) {
    static const char *const LIBS[] = {"libcrypto_python.so"};   /* what lib-dynload modules need beside libpython */
    char v[2 * PATH_MAX + 32];
    const char *old = getenv("LD_LIBRARY_PATH");
    const char *tu = getenv("TU_LIBDIR");
    if (!tu || !*tu) { setenv("TU_LIBDIR", libdir, 1); tu = libdir; }
    if (!old || !on_path(old, libdir)) {   /* the linker read the variable before main: for this process the libraries are loaded by path, the children get the variable */
        for (size_t i = 0; i < sizeof LIBS / sizeof *LIBS; i++) { snprintf(v, sizeof v, "%s/%s", libdir, LIBS[i]); dlopen(v, RTLD_NOW | RTLD_GLOBAL); }
        snprintf(v, sizeof v, "%s%s%s", libdir, old && *old ? ":" : "", old && *old ? old : "");
        setenv("LD_LIBRARY_PATH", v, 1);
    }
    snprintf(v, sizeof v, "%s/libcapstone.so", libdir);
    if (access(v, R_OK) == 0) setenv("LIBCAPSTONE_PATH", libdir, 0);   /* the capstone package's own variable: the folder of libcapstone.so */
}

static void signals(void) {
    sigset_t none; sigemptyset(&none); sigprocmask(SIG_SETMASK, &none, NULL);
    static const int S[] = {SIGTERM, SIGINT, SIGHUP, SIGQUIT, SIGPIPE, SIGCHLD, SIGALRM, SIGUSR1, SIGUSR2};
    for (size_t i = 0; i < sizeof S / sizeof *S; i++) signal(S[i], SIG_DFL);
}

static int number(const char *s) { char *e; long n = s && *s ? strtol(s, &e, 10) : 0; return n > 0 && !*e && n < 1024 ? (int)n : 0; }

int main(int argc, char **argv) {
    signals();
    find_self(argc ? argv[0] : NULL);
    libraries();
    if (!tupy_home(argc, argv)) {
        fprintf(stderr, "tupy: no Python library: TUPY_HOME is %s, and none is beside %s or the script\n", getenv("TUPY_HOME") ? getenv("TUPY_HOME") : "not set", self);
        return 120;
    }
    setenv("TUPY_HOME", home, 1);

    PyStatus st;
    PyPreConfig pre;
    PyPreConfig_InitPythonConfig(&pre);
    pre.use_environment = 0;
    pre.utf8_mode = 1;
    pre.configure_locale = 1;   /* LC_CTYPE only; Android's locales are all UTF-8 */
    st = Py_PreInitializeFromBytesArgs(&pre, argc, argv);
    if (PyStatus_Exception(st)) Py_ExitStatusException(st);

    PyConfig c;
    PyConfig_InitPythonConfig(&c);
    c.use_environment = 0;
    c.parse_argv = 1;
    c.user_site_directory = 0;
    c.pathconfig_warnings = 0;
    if (!number(getenv("TUPY_CPU_COUNT"))) c.cpu_count = number(getenv("J")) ? number(getenv("J")) : -1;
    else c.cpu_count = number(getenv("TUPY_CPU_COUNT"));
#define STR(field, value) do { st = PyConfig_SetBytesString(&c, &c.field, value); if (PyStatus_Exception(st)) goto fail; } while (0)
    STR(home, home);
    STR(program_name, self);
    STR(executable, self);
    STR(base_executable, self);
    st = PyConfig_SetBytesArgv(&c, argc, argv);
    if (PyStatus_Exception(st)) goto fail;
    st = Py_InitializeFromConfig(&c);
    if (PyStatus_Exception(st)) goto fail;
    PyConfig_Clear(&c);
    return Py_RunMain();
fail:
    PyConfig_Clear(&c);
    Py_ExitStatusException(st);
}
