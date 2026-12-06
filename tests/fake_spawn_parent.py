"""A stand-in Taskuary for tests/test_unpack_folder.py: it starts children down spawn's road, says their pids, and waits to be killed.

TQ_SPAWN_MODE=parent (the default): one tied child that starts a grandchild of its own, and one child started `outlive=True`; prints
`<child> <grandchild> <outliver>`. TQ_SPAWN_MODE=sleep: just a process that runs until it is ended; =say: one line said, and it ends;
=agent: an agent that starts a command of its own that runs on, writes that command's pid to the file TQ_SPAWN_PID names, and waits."""
import os, subprocess, sys, time

# every sleep here is the point: each is a process that runs on until the test ends it (120 s is 'for good' to a test)
from pathlib import Path

if os.environ.get('TQ_SPAWN_MODE') == 'sleep': time.sleep(120); sys.exit()      # the sleep is the point: runs until it is ended
if os.environ.get('TQ_SPAWN_MODE') == 'agent':
    kid = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])      # the sleep is the point: a command that runs on
    Path(os.environ['TQ_SPAWN_PID']).write_text(str(kid.pid)); time.sleep(120); sys.exit()      # the sleep is the point: the agent waits
if os.environ.get('TQ_SPAWN_MODE') == 'say': print('the page is open'); sys.exit(3)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskuary import spawn

SLEEP = 'import time; time.sleep(120)'      # the sleep is the point: a child that outlives its parent unless ended
KID = 'import subprocess, sys, time; p = subprocess.Popen([sys.executable, "-c", %r]); print(p.pid, flush=True); time.sleep(120)' % SLEEP      # the sleep is the point: a child that stays up
kid = spawn.popen([sys.executable, '-c', KID], stdout=subprocess.PIPE, text=True)
grand = kid.stdout.readline().strip()
out = spawn.popen([sys.executable, '-c', SLEEP], outlive=True)
print(kid.pid, grand, out.pid, flush=True)
time.sleep(120)      # the sleep is the point: the parent stays up until the test ends it
