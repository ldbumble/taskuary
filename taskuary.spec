# PyInstaller spec: one-file Taskuary desktop exe with the web UI bundled.
# Build: pip install .[desktop,build,bundle] && pyinstaller taskuary.spec
# Output: dist/Taskuary.exe - double-click, native window, data in ~/.taskuary. TASKUARY_ONEDIR=1: dist/Taskuary/ for the installer.
import os, sys

from PyInstaller.utils.hooks import collect_all

sys.path.insert(0, os.path.abspath(SPECPATH))   # noqa: F821 - PyInstaller injects it
from taskuary import deps                # ONE list of what the desktop build ships


def _collect(*names):
    """Everything those packages need, or a loud line saying what the exe will be missing.

    A card that needs an optional package cannot be told "pip install it" on a double-clicked
    exe - there is no Python there to install into. So the download arrives complete: the
    packages in deps.BUNDLE are collected here, DATA FILES INCLUDED, which is not optional for
    boto3 (botocore is mostly JSON service models) or pyodbc. Missing from the build machine is
    a build that quietly ships without them, so say so while there is somebody reading."""
    datas, bins, hidden, gone = [], [], [], []
    for n in names:
        try:
            d, b, h = collect_all(n)
            datas += d; bins += b; hidden += h
        except Exception:
            gone.append(n)
    if gone:
        print(f'taskuary.spec: NOT in this build - {", ".join(gone)} '
              f'(pip install .[desktop,build,bundle] first, or those cards ship dead)')
    return datas, bins, hidden


# the interactive terminal needs pywinpty's binaries too (conpty.dll, winpty-agent.exe...); pyte
# renders session transcripts (terminal.render) and wcwidth, which it uses, ships data tables;
# pip rides along so the Install button works on the exe as well (deps._pip_here); imageio_ffmpeg with its ffmpeg binary, a data
# file of imageio_ffmpeg.binaries that get_ffmpeg_exe() looks for (as PyInstaller's own hook collects it): a post's video made MP4
datas, bins, hidden = _collect('winpty', 'wcwidth', 'pip', 'imageio_ffmpeg', *deps.BUNDLE)          # ...by its module: BUNDLE alone is PyInstaller's, the Mac's .app

a = Analysis(['taskuary/desktop.py'],
             # templates/ too: the operator documents (SOUL.md, CODING.md, TRIAGE.md...) seed the store
             # from here, and a build without them ran every prompt with no constitution (audit 2026-09-02)
             # EVERY DATA FILE THE WHEEL SHIPS, or the exe is a different program. lanes.json is
             # read by workerstate AT IMPORT, and funnel imports workerstate - so an exe without it
             # answered 500 on the Timeline, the Assistant, /api/setup, /api/problems and every
             # report, for ever, while the wheel was fine (a second machine's log, 2026-09-22:
             # FileNotFoundError on lanes.json under the exe's own _MEI extraction directory).
             # Keep this list beside
             # [tool.setuptools.package-data] in pyproject.toml: the two must say the same thing.
             datas=[('LICENSE', '.'), ('LICENSE-MIT', '.'), ('NOTICE', '.'),
                    ('taskuary/web', 'taskuary/web'), ('taskuary/templates', 'taskuary/templates'),
                    ('taskuary/swarm_skills', 'taskuary/swarm_skills'),
                    ('taskuary/skills', 'taskuary/skills'), ('taskuary/starter_skills', 'taskuary/starter_skills'), ('taskuary/*.json', 'taskuary'),   # lanes, triage kind rules, settings schema, connector catalogue
                    ('taskuary/whatsapp', 'taskuary/whatsapp'), ('taskuary/launcher', 'taskuary/launcher'), ('taskuary/demo_assets', 'taskuary/demo_assets'),   # the demo's chart picture
                    # the help pages docs.search reads (lookups.SITE_DOCS): left out, an installed app's Assistant could not
                    # answer how Taskuary itself works (TQ-1251: "Taskuary doesnt know about itself")
                    ('docs/site/*.md', 'docs/site'), *datas],
             binaries=bins,
             hiddenimports=['taskuary.server', 'taskuary.gate', 'taskuary.cli', 'taskuary.sandbox_win', 'taskuary.sandboxsetup', 'taskuary.uninstall', 'taskuary.diskclean', 'taskuary.ptyrelay',   # ...the modules an agent's launchers run (desktop.as_module)
                            'webview.platforms.edgechromium', 'webview.platforms.winforms',
                            'websockets', 'uvicorn.protocols.websockets.websockets_impl', 'pyte', *hidden],
             excludes=['tkinter', 'matplotlib', 'PIL'])
pyz = PYZ(a.pure)
# UP THE INSTANT IT IS DOUBLE-CLICKED (the owner, 2026-10-15: "when you hit taskuary.exe it should startup right away instant, if
# you need to load just do the ... screen like waiting to startup"): a one-file exe unpacks its whole bundle before any of our code
# runs, and nothing was on screen for that. The bootloader shows this image first; desktop.py says what it is doing on it and
# closes it the moment the window is up.
# no text line: the bootloader writes every file it unpacks there (botocore/data/...json.gz), which read as noise
MAC = sys.platform == 'darwin'          # its bootloader has no splash; the window draws its own the moment it opens
splash = None if MAC else Splash('assets/splash.png', binaries=a.binaries, datas=a.datas, minify_script=True, always_on_top=False)
# TASKUARY_ONEDIR=1: the folder TaskuarySetup.exe installs (installer/taskuary.iss) - nothing unpacked to %TEMP% on each start.
# Without it: the one-file Taskuary.exe, which installs made before the installer still update from.
if MAC:
    # Taskuary.app, for the disk image tools/mac_dmg.sh makes. Unsigned but for the ad-hoc signature Apple's own chips need to run anything.
    from importlib.metadata import version
    v = version('taskuary')
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Taskuary', console=False, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name='Taskuary', upx=False)
    app = BUNDLE(coll, name='Taskuary.app', icon=os.getenv('TASKUARY_ICNS'), bundle_identifier='com.taskuary.app', version=v,
                 info_plist={'CFBundleVersion': v, 'NSHighResolutionCapable': True, 'LSMinimumSystemVersion': '12.0',
                             'NSMicrophoneUsageDescription': 'Taskuary hears you when you press the microphone.'})
elif os.getenv('TASKUARY_ONEDIR'):
    exe = EXE(pyz, a.scripts, splash, [], exclude_binaries=True, name='Taskuary', console=False, upx=False, icon='assets/taskuary.ico')
    coll = COLLECT(exe, a.binaries, a.datas, splash.binaries, name='Taskuary', upx=False)
else:
    exe = EXE(pyz, a.scripts, splash, splash.binaries, a.binaries, a.datas, name='Taskuary', console=False, upx=False,
              icon='assets/taskuary.ico')
