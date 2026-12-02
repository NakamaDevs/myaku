#include <stdint.h>
typedef struct {
    uint64_t cpu[4], total, free, compressed, wired, swap_used, swap_total, swapins, swapouts;
    uint32_t pressure, page_size;
    int vm_ok, cpu_ok, swap_ok, pressure_ok;
} SystemCounters;
typedef struct {
    uint64_t start, cpu_ns, footprint, resident, read_bytes, write_bytes;
} ProcessCounters;
int scope_pids(int *pids, int capacity);
int scope_process(int pid, ProcessCounters *out, char *name, int capacity);
SystemCounters scope_system(void);
