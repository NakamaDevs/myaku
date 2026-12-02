#include "../Sources/Counters.h"
#include <assert.h>
#include <stdio.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
static double usage(void) {
    struct rusage r;
    assert(getrusage(RUSAGE_SELF, &r) == 0);
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) / 1e6;
}
int main(void) {
    ProcessCounters a, b;
    char name[256] = {0};
    assert(scope_process(getpid(), &a, name, 256) == 0);
    double start = usage();
    volatile unsigned long n = 1;
    while (usage() - start < 0.15)
        for (int i = 0; i < 10000; i++)
            n = n * 3 + 1;
    double elapsed = usage() - start;
    assert(scope_process(getpid(), &b, name, 256) == 0);
    double cpu = (b.cpu_ns - a.cpu_ns) / 1e9;
    assert(cpu > elapsed * 0.85 && cpu < elapsed * 1.15);
    assert(a.start == b.start && b.footprint > 0);
    assert(scope_process(-1, &b, name, 256) != 0);
    SystemCounters s = scope_system();
    assert(s.cpu_ok && s.vm_ok && s.total > 0 && s.page_size > 0);
    printf("PASS: CPU units agree with getrusage (%.3fs vs %.3fs); native memory and invalid PID "
           "checks passed.\n",
           cpu, elapsed);
}
