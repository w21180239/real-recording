/* Slows the clocks of a program down: LD_PRELOAD this with PACE=2 for half speed. Every process that gets the
 * same PACE_MONO and PACE_REAL (ns, the moment the slow clocks start from) sees the same slow time, so the X
 * server and all of a browser's processes agree. Waits are stretched to match. CPU clocks stay as they are.
 * gcc -O2 -shared -fPIC -o pace.so pace.c */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <linux/futex.h>
#include <poll.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdarg.h>
#include <stdlib.h>
#include <sys/epoll.h>
#include <sys/select.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

#define G 1000000000LL
typedef long long ns;
static double pace = 1;
static ns mono, real;
static long (*sys)(long, ...);

#define REAL(name) ({ static __typeof__(&name) f; if (!f) f = (__typeof__(&name))dlsym(RTLD_NEXT, #name); f; })

__attribute__((constructor)) static void begin(void) {
    const char *p = getenv("PACE"), *m = getenv("PACE_MONO"), *r = getenv("PACE_REAL");
    if (p && m && r) pace = atof(p), mono = atoll(m), real = atoll(r);
}
static ns of(const struct timespec *t) { return t->tv_sec * G + t->tv_nsec; }
static struct timespec to(ns v) { if (v < 0) v = 0; return (struct timespec){v / G, v % G}; }
static ns base(clockid_t c) {
    switch (c) {
    case CLOCK_MONOTONIC: case CLOCK_MONOTONIC_RAW: case CLOCK_MONOTONIC_COARSE: case CLOCK_BOOTTIME: return mono;
    case CLOCK_REALTIME: case CLOCK_REALTIME_COARSE: return real;
    default: return -1;
    }
}
static ns slow(ns t, ns b) { return b + (ns)((t - b) / pace); }   /* true time -> what the program sees */
static ns wake(ns t, ns b) { return b + (ns)((t - b) * pace); }   /* a deadline the program names -> true time */
static ns stretch(ns d) { return (ns)(d * pace); }
static int longer(int ms) { return ms > 0 ? (int)(ms * pace) : ms; }
static ns guess(const struct timespec *t) { return t->tv_sec > 1000000000 ? real : mono; }

int clock_gettime(clockid_t c, struct timespec *t) {
    int r = REAL(clock_gettime)(c, t);
    ns b = base(c);
    if (!r && b >= 0 && pace != 1) *t = to(slow(of(t), b));
    return r;
}
int gettimeofday(struct timeval *restrict v, void *restrict z) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    if (v) v->tv_sec = t.tv_sec, v->tv_usec = t.tv_nsec / 1000;
    return 0;
}
time_t time(time_t *out) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    if (out) *out = t.tv_sec;
    return t.tv_sec;
}
int clock_nanosleep(clockid_t c, int flags, const struct timespec *want, struct timespec *left) {
    ns b = base(c);
    struct timespec t = b < 0 ? *want : flags & TIMER_ABSTIME ? to(wake(of(want), b)) : to(stretch(of(want)));
    int r = REAL(clock_nanosleep)(c, flags, &t, left);
    if (r == EINTR && left && b >= 0 && !(flags & TIMER_ABSTIME)) *left = to((ns)(of(left) / pace));
    return r;
}
int nanosleep(const struct timespec *want, struct timespec *left) {
    int r = clock_nanosleep(CLOCK_MONOTONIC, 0, want, left);
    if (r) errno = r;
    return r ? -1 : 0;
}
int usleep(useconds_t us) { struct timespec t = to(us * 1000LL); return nanosleep(&t, 0); }
unsigned sleep(unsigned s) { struct timespec t = {s, 0}, left = {0, 0}; return nanosleep(&t, &left) ? left.tv_sec : 0; }
int poll(struct pollfd *f, nfds_t n, int ms) { return REAL(poll)(f, n, longer(ms)); }
int ppoll(struct pollfd *f, nfds_t n, const struct timespec *w, const sigset_t *s) {
    struct timespec t;
    if (w) t = to(stretch(of(w)));
    return REAL(ppoll)(f, n, w ? &t : 0, s);
}
int epoll_wait(int e, struct epoll_event *v, int n, int ms) { return REAL(epoll_wait)(e, v, n, longer(ms)); }
int epoll_pwait(int e, struct epoll_event *v, int n, int ms, const sigset_t *s) { return REAL(epoll_pwait)(e, v, n, longer(ms), s); }
int epoll_pwait2(int e, struct epoll_event *v, int n, const struct timespec *w, const sigset_t *s) {
    struct timespec t;
    if (w) t = to(stretch(of(w)));
    return REAL(epoll_pwait2)(e, v, n, w ? &t : 0, s);
}
int select(int n, fd_set *restrict r, fd_set *restrict w, fd_set *restrict x, struct timeval *restrict v) {
    struct timeval t;
    if (v) { ns d = stretch(v->tv_sec * G + v->tv_usec * 1000LL); t.tv_sec = d / G; t.tv_usec = d % G / 1000; }
    return REAL(select)(n, r, w, x, v ? &t : 0);
}
int pselect(int n, fd_set *restrict r, fd_set *restrict w, fd_set *restrict x, const struct timespec *restrict v, const sigset_t *restrict s) {
    struct timespec t;
    if (v) t = to(stretch(of(v)));
    return REAL(pselect)(n, r, w, x, v ? &t : 0, s);
}
int pthread_cond_timedwait(pthread_cond_t *restrict c, pthread_mutex_t *restrict m, const struct timespec *restrict w) {
    static int (*f)(pthread_cond_t *, pthread_mutex_t *, const struct timespec *);
    if (!f && !(f = dlvsym(RTLD_NEXT, "pthread_cond_timedwait", "GLIBC_2.3.2"))) f = dlsym(RTLD_NEXT, "pthread_cond_timedwait");
    struct timespec t = to(wake(of(w), guess(w)));  /* its clock is hidden in the condition; the size of the number tells it */
    return f(c, m, &t);
}
int pthread_cond_clockwait(pthread_cond_t *c, pthread_mutex_t *m, clockid_t k, const struct timespec *w) {
    struct timespec t = to(wake(of(w), base(k)));
    return REAL(pthread_cond_clockwait)(c, m, k, &t);
}
int sem_timedwait(sem_t *restrict s, const struct timespec *restrict w) {
    struct timespec t = to(wake(of(w), real));
    return REAL(sem_timedwait)(s, &t);
}
int timerfd_settime(int fd, int flags, const struct itimerspec *w, struct itimerspec *old) {
    struct itimerspec t = {to(stretch(of(&w->it_interval))), to(stretch(of(&w->it_value)))};
    if (flags & TFD_TIMER_ABSTIME && of(&w->it_value)) t.it_value = to(wake(of(&w->it_value), guess(&w->it_value)));
    return REAL(timerfd_settime)(fd, flags, &t, old);
}
long syscall(long number, ...) {
    va_list v;
    long a[6];
    va_start(v, number);
    for (int i = 0; i < 6; i++) a[i] = va_arg(v, long);
    va_end(v);
    if (!sys) sys = dlsym(RTLD_NEXT, "syscall");
    if (number == SYS_clock_gettime && pace != 1) return clock_gettime(a[0], (struct timespec *)a[1]);
    struct timespec t, *w = (struct timespec *)a[3];
    if (number == SYS_futex && w && pace != 1) {
        int op = a[1] & FUTEX_CMD_MASK;
        if (op == FUTEX_WAIT) t = to(stretch(of(w))), a[3] = (long)&t;
        else if (op == FUTEX_WAIT_BITSET) t = to(wake(of(w), a[1] & FUTEX_CLOCK_REALTIME ? real : mono)), a[3] = (long)&t;
    }
    return sys(number, a[0], a[1], a[2], a[3], a[4], a[5]);
}
