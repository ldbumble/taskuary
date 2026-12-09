"""THE LAPTOP'S HEADROOM: CPU and free RAM sampled, and a run let start only while both have room (the owner, 2026-12-08: more than 2
agents is fine, "but monitor" - his laptop crashed under parallel walks before). No psutil: Windows' own counters through ctypes,
/proc on Linux, vm_stat/sysctl on a Mac.

    python tools/realloop/monitor.py            # one sample as JSON"""
import ctypes, json, os, subprocess, sys, time

CPU_MAX, FREE_MIN_GB = 85.0, 2.0          # ...back off above this CPU, or with less RAM free than this

if os.name == 'nt':
    class _MEM(ctypes.Structure):
        _fields_ = [('len', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong),
                    ('ptotal', ctypes.c_ulonglong), ('pfree', ctypes.c_ulonglong), ('vtotal', ctypes.c_ulonglong), ('vfree', ctypes.c_ulonglong), ('xfree', ctypes.c_ulonglong)]
    def _times():
        i, k, u = (ctypes.c_ulonglong() for _ in range(3))
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
        return i.value, k.value + u.value              # ...kernel time includes idle
    def free_gb():
        m = _MEM(); m.len = ctypes.sizeof(_MEM); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.free / 2**30
elif sys.platform == 'darwin':
    def _times():
        t = [int(x) for x in subprocess.run(['sysctl', '-n', 'kern.cp_time'], capture_output=True, text=True).stdout.split() or [0, 0, 0, 0, 1]]
        return t[-1], sum(t)
    def free_gb():
        o = subprocess.run(['vm_stat'], capture_output=True, text=True).stdout
        pg = lambda k: int(next((l.split(':')[1].strip(' .') for l in o.splitlines() if l.startswith(k)), '0'))
        return (pg('Pages free') + pg('Pages inactive')) * 4096 / 2**30
else:
    def _times():
        t = [int(x) for x in open('/proc/stat').readline().split()[1:]]; return t[3] + t[4], sum(t)
    def free_gb():
        return next(int(l.split()[1]) for l in open('/proc/meminfo') if l.startswith('MemAvailable')) / 2**20


def cpu(secs=1.0) -> float:
    "Busy share of every core over `secs`, in percent."
    i0, t0 = _times(); time.sleep(secs); i1, t1 = _times()
    return round(100 * (1 - (i1 - i0) / max(1, t1 - t0)), 1)


def sample(secs=1.0) -> dict:
    c, f = cpu(secs), round(free_gb(), 2)
    return {'at': round(time.time(), 1), 'cpu': c, 'free_gb': f, 'room': c < CPU_MAX and f > FREE_MIN_GB}


def wait_for_room(log=None, every=10.0, need=3) -> dict:
    "Blocks until `need` samples in a row have room - a peak that passes is not room - each sample appended to `log` (a JSONL path)."
    ok = 0
    while True:
        s = sample(2.0)
        if log:
            with open(log, 'a', encoding='utf-8') as f: f.write(json.dumps(s) + '\n')
        ok = ok + 1 if s['room'] else 0
        if ok >= need: return s
        time.sleep(every)


if __name__ == '__main__': print(json.dumps(sample()))
