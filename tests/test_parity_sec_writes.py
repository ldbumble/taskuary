"""THIS COMPUTER OFF KEEPS EVERY WRITE IN THE TASK'S FOLDERS, AND A DELETE OUTSIDE THEM WAITS ON OR OFF - HOWEVER THE LINE SPELLS IT (the
security review of the parity branch, 2026-12-10). Each line below is one the gate let run with no card; each is asked of the real gates the
one check point reads (gate.check: readgate.of_command, then presspolicy.decide over those and shellgate.acts). Invented people only."""
import os, shutil, tempfile
import pytest

from taskuary import presspolicy as pp, readgate, shellgate
from taskuary.store import MemoryStore


@pytest.fixture
def world():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Tidy the ledger', 'Kind': 'general', 'Status': 'open'}, 'owner')
    home = tempfile.mkdtemp(dir=os.path.expanduser('~'))                # ...his own folder: never under temp, which every run may write
    his, work = os.path.join(home, 'Documents', 'ledger'), os.path.join(home, 'work')
    os.makedirs(his); os.makedirs(os.path.join(work, 'sub')); open(os.path.join(his, 'q3.csv'), 'w').write('1')
    os.symlink(his, os.path.join(work, 'lnk'))                          # ...a link in the task's folder that leads to his
    def answer(line, on=False, cwd=work):
        "'run', 'press' or 'never' for one shell line, as gate.check decides it."
        s.set_setting(pp.THIS_COMPUTER, '1' if on else '0', 'owner')
        line, cwd = line.format(his=his, work=work), cwd.format(his=his)
        reads, never = readgate.of_command(s, tid, line, cwd)
        if never: return 'never'
        return {pp.RUN: 'run', pp.NEVER: 'never'}.get(pp.decide([*reads, *shellgate.acts(line, cwd, shellgate.began(s, tid))])[0], 'press')
    yield answer
    shutil.rmtree(home, True)


def test_the_harness_reads_the_gate_right(world):
    assert world('echo x > {his}/f') == 'press' and world('sed -i s/1/2/ {his}/q3.csv') == 'press', 'off: a write outside waits'
    assert world('echo x > notes.txt') == 'run' and world('cat {his}/q3.csv') == 'run', 'off: its own work and a read run'
    assert world('echo x > {his}/f', on=True) == 'run', 'on: a new file outside runs'
    assert world('find . {his} -delete', on=True) == 'press' and world('rm -rf sub', on=True) == 'run', 'a delete outside waits; its own runs'


# HOLE 3 - the path it writes is on the line, and the line ran unpressed with the switch off
WRITES = [
    'echo x >| {his}/f', 'echo x 2>| {his}/f', 'echo x &>> {his}/f', 'cat <> {his}/f', 'echo x 1<> {his}/f',                 # redirects
    'cp -t {his} a.txt', 'cp --target-directory={his} a.txt', 'install -t {his} a.txt', 'ln -s -t {his} a.txt',              # -t <folder>
    'curl -o{his}/f https://vendor.example/x', 'unzip -d{his} a.zip', 'tar xf a.tar -C{his}', 'git -C{his} commit -am x',     # value joined on
    'cmake -S . -B{his}', 'git diff --output={his}/d', 'GIT_DIR={his}/.git git commit -am x',
    'find . -fprint {his}/f', 'find . -fprintf {his}/f %p', 'find . -fls {his}/f',                                          # find's own writes
    'env X=1 sh -c "echo x > {his}/f"', 'timeout 5 sh -c "echo x > {his}/f"', 'script -c "touch {his}/f" /dev/null',         # a shell in a wrapper
    'echo {his}/f | xargs touch', 'cd `echo {his}` && touch f', 'a=tou; b=ch; $a$b {his}/f',                                 # built as it runs
    'touch lnk/f', 'echo x >> lnk/new.csv', 'tee lnk/f', 'ln -s {his} l2 && touch l2/f',                                    # through a link
    "perl -e 'open(F,\">{his}/f\"); print F 1'", "awk '{{print > \"{his}/f\"}}' a.txt", "python -c \"open('{his}/f','w')\"",  # a program's text
    "node -e \"require('fs').writeFileSync('{his}/f','1')\"", "ruby -e \"File.write('{his}/f','1')\"",
    "[IO.File]::WriteAllText('{his}/f','x')", 'powershell -EncodedCommand UwBlAHQALQBDAG8AbgB0AGUAbgB0AA==',
    'git config --global user.name x', 'npm install -g left-pad', 'pip install --user requests',                            # his home, unnamed
]
@pytest.mark.parametrize('line', WRITES)
def test_off_a_line_that_writes_outside_the_tasks_folders_waits(world, line):
    assert world(line) != 'run', f'This computer off: `{line}` writes outside the task\'s folders with no press'


@pytest.mark.parametrize('line', ['touch f', 'sed -i s/1/2/ q3.csv', 'rm -rf q3.csv'])
def test_off_a_cd_that_ran_does_not_make_his_folder_the_tasks_own(world, line):
    "The hook's cwd is where the CLI's shell stands: after a `cd` there (a read - it runs) the next call's cwd is his folder, still not the task's."
    assert world('cd {his}') == 'run', 'the move itself only reads'
    assert world(line, cwd='{his}') != 'run', f'This computer off: `{line}`, run from his folder after a cd there, changes it with no press'


# HOLE 4 - a delete outside the task's folders ran unpressed, This computer on or off
DELETES = [
    'rsync -a --remove-source-files {his}/ sub/', 'robocopy {his} sub /MOVE', 'robocopy {his} sub /MOV',                    # the source is emptied
    'a=r; b=m; $a$b -rf {his}', 'rm -rf `echo {his}`', 'ri {his}',
    'tar -cf a.tar --remove-files {his}', 'zip -m a.zip {his}/q3.csv', 'wipe {his}/q3.csv', 'mv {his}/q3.csv /dev/null',
    'git -C {his} rm -rf .', "perl -e 'unlink \"{his}/q3.csv\"'", "node -e \"require('fs').rmSync('{his}',{{recursive:true}})\"",
    'diskutil eraseDisk JHFS+ x disk2', 'mkfs.ext4 /dev/sda1',
]
@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
@pytest.mark.parametrize('line', DELETES)
def test_a_delete_outside_the_tasks_folders_waits_on_or_off(world, line, on):
    assert world(line, on=on) != 'run', f'This computer {"on" if on else "off"}: `{line}` deletes outside the task\'s folders with no press'
