#include "Counters.h"
#include <libproc.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/sysctl.h>

int scope_pids(int *pids, int capacity) { return proc_listallpids(pids, capacity * sizeof(int)); }
int scope_process(int pid, ProcessCounters *out, char *name, int capacity) {
    struct rusage_info_v4 r = {0};
    if (proc_pid_rusage(pid, RUSAGE_INFO_V4, (rusage_info_t *)&r))
        return -1;
    out->start = r.ri_proc_start_abstime;
    mach_timebase_info_data_t timebase;
    mach_timebase_info(&timebase);
    // rusage CPU time is Mach ticks, not nanoseconds on Apple Silicon.
    out->cpu_ns = (uint64_t)(((__uint128_t)r.ri_user_time + r.ri_system_time) * timebase.numer /
                             timebase.denom);
    out->footprint = r.ri_phys_footprint;
    out->resident = r.ri_resident_size;
    out->read_bytes = r.ri_diskio_bytesread;
    out->write_bytes = r.ri_diskio_byteswritten;
    if (proc_name(pid, name, capacity) <= 0)
        strncpy(name, "unknown", capacity - 1);
    return 0;
}
SystemCounters scope_system(void) {
    SystemCounters s = {0};
    size_t size = sizeof(s.total);
    sysctlbyname("hw.memsize", &s.total, &size, NULL, 0);
    size = sizeof(s.pressure);
    s.pressure_ok =
        sysctlbyname("kern.memorystatus_vm_pressure_level", &s.pressure, &size, NULL, 0) == 0;
    struct xsw_usage swap = {0};
    size = sizeof(swap);
    s.swap_ok = sysctlbyname("vm.swapusage", &swap, &size, NULL, 0) == 0;
    s.swap_used = swap.xsu_used;
    s.swap_total = swap.xsu_total;
    vm_size_t page = 0;
    host_page_size(mach_host_self(), &page);
    s.page_size = (uint32_t)page;
    vm_statistics64_data_t vm = {0};
    mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
    s.vm_ok = host_statistics64(mach_host_self(), HOST_VM_INFO64, (host_info64_t)&vm, &count) ==
              KERN_SUCCESS;
    s.free = (uint64_t)vm.free_count * page;
    s.compressed = (uint64_t)vm.compressor_page_count * page;
    s.wired = (uint64_t)vm.wire_count * page;
    s.swapins = vm.swapins;
    s.swapouts = vm.swapouts;
    host_cpu_load_info_data_t cpu = {0};
    count = HOST_CPU_LOAD_INFO_COUNT;
    s.cpu_ok = host_statistics(mach_host_self(), HOST_CPU_LOAD_INFO, (host_info_t)&cpu, &count) ==
               KERN_SUCCESS;
    for (int i = 0; i < 4; i++)
        s.cpu[i] = cpu.cpu_ticks[i];
    return s;
}
