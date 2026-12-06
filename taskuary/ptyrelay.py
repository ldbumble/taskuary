"""A pane's pty, made by the user its CLI runs as (terminal._RelayPty).

Inside the Windows wall an agent runs as a user of its own, and a pseudoconsole cannot be handed across that start (phase 0:
CreateProcessWithLogonW refuses one, error 87). So that user runs this, which makes the pty itself and carries it over its own pipes: the
pty's output out as bytes; in, a JSON line each, his keys ["w", text] and the pane's size ["r", rows, cols]. It ends with its CLI, and its
CLI with it.
"""
import json, os, sys, threading

def argv(rows, cols, cmd) -> list: return [sys.executable, '-m', 'taskuary.ptyrelay', str(rows), str(cols), *map(str, cmd)]
def line(*a) -> bytes: return (json.dumps(a) + '\n').encode()

def main(args) -> int:
    from winpty import PtyProcess
    p, out = PtyProcess.spawn(args[2:], dimensions=(int(args[0]), int(args[1]))), sys.stdout.buffer
    def pump():
        try:
            while True: out.write(p.read(65536).encode('utf-8', 'replace')); out.flush()
        except (EOFError, OSError): pass
        os._exit(p.exitstatus or 0)
    threading.Thread(target=pump, daemon=True).start()
    for l in sys.stdin.buffer:
        try: op, *a = json.loads(l)
        except ValueError: continue
        if op == 'w': p.write(a[0])
        elif op == 'r': p.setwinsize(*a)
    p.terminate(force=True)                     # ...its pipe closed: the pane is gone, or Taskuary is
    return 0

if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
