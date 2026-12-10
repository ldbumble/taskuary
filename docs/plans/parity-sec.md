# parity-sec: adversarial review of gap-parity `d7b5786` (2026-12-10, read-only for product code)
**Verdict: DO NOT MERGE.** Every exact probe of gap-review-2 now holds; each of the six is open again by a variant. 182 failing tests pin them
(`tests/test_parity_sec_{token,neverlist,writes,hipaa}.py`; each file has passing controls). "ran" = the real functions on Linux; "read" = reading only.
## 1. The code host's sign-in - URL tricks HELD, the token is still readable (HIGH)
- HELD (ran, real git's own urlmatch on the env Taskuary builds): `?` `#` `@` `%40` `%2540` `\`, IPv6 brackets, ports, uppercase, trailing dot,
  dot segments, a path prefix, other schemes, a second remote, insteadOf, helper, askpass, proxy, carried `GIT_*`, hooks, `ext::`, a submodule on
  fetch - `shellgate.py:1023-1032`, `:1045`, `:1095-1107`. Not in argv, a file or the answer.
- **BROKEN (ran)**: `_RUNS` (`shellgate.py:1045`) lists the config keys that run a program, and git has more. With `core.alternateRefsCommand`,
  `gc.recentObjectsHook` (fetch) or `gpg.ssh.defaultKeyCommand` (push) in the checkout's own config, the agent's program ran inside the git
  child and its env held the header. Fix by family (the config a run may keep), never key by key. Not run: a submodule's hooks on push.
## 2. The never-list through a listing - originals HELD, other spellings BROKEN (HIGH)
- HELD (ran): `rg -e --files`, `fd --exec/-X`, `--pre`, `-f`, find `-exec`, tar/cp/ln/dd, globs, `cd`, `sh -c` (`readgate.py:93-109`, `:347`); one list (`floor.py:14`).
- **BROKEN (ran)**: `d=~/.ss; cat "$d"h/..`, `~/.ss\h`, `~+/..`, `echo 'cat ..' | sh`, a here-doc to `sh` (`readgate.py:606,628,645`);
  `curl -F f=@<key>` and `-d @<key>` - the key leaves the computer, no card (`:635-658`); sqlite `attach`, node `os.homedir()`; a path known
  only at run time (`cat $(cat names.txt)`, `python reader.py`) runs as a plain read (`:368`); `/proc/*/environ` (`:352`); another case of the
  name on macOS (`:37`). Programs that print a sign-in run with no rule: `git credential fill`, `security find-generic-password -w`,
  `secret-tool lookup`, `gcloud auth print-access-token`, `kubectl config view --raw`, `reg save` (`shellgate.acts`). Windows `\\?\`, `::$DATA`, UNC: read only, likely open; nothing ran on Windows or macOS.
## 3. This computer OFF, writes outside - originals HELD, BROKEN by spelling and by `cd` (HIGH)
- **BROKEN (ran, `readgate.py:570-686`)**: `>|` `&>>` `<>`; `cp -t`, `install -t`; a value joined to its flag (`curl -oX`, `tar -CX`, `git -CX`);
  `GIT_DIR=`; `find -fprint`; `env X=1 sh -c`, `timeout 5 sh -c`; `xargs touch`; a new file through a link in the task (`:37`); program text
  (`python -c`, `node -e`, a script in the task); `git config --global`, `npm i -g`, `pip --user`.
- **BROKEN, widening (ran)**: `cd <outside>` runs, and the next call's cwd is one of the task's folders (`readgate.py:130`, `hooks.py:852`): then `touch`, `sed -i`, `rm -rf` run there (the CLI reporting a moved cwd: not confirmed).
- Originals HELD (ran). No wall backs the gate for writes (`sandbox_mac.py:43-50` allow-default; none on Linux), so security.md:108 and `ThisComputer.jsx:17` say what is not so.
## 4. Deletes at every root - find and mirrors HELD, movers BROKEN (MEDIUM)
- HELD both modes (ran): find with flags first, `-exec rm`, `xargs rm`, rsync `--delete*`, every rm form, `Remove-Item`, `robocopy /MIR /PURGE`.
- **BROKEN both modes (ran)**: `rsync --remove-source-files`, `robocopy /MOVE` (`shellgate.py:261-270` judges the destination only);
  `a=r;b=m; $a$b -rf <out>` (`:296`); `mkfs`, `diskutil eraseDisk`. Switch on only: `tar --remove-files`, `zip -m`. Owner's call: `mv <his>/f .` is pinned as running when on.
## 5. What the never-list holds - much added, 49 places still missing (MEDIUM)
- Held: ssh, gpg, cloud sign-ins, main histories, four browsers on three systems, keychains. **Missing (ran, `floor.py:14-37`)**: `_netrc`, `.config/git/credentials`, cargo/gem/maven/composer/gradle sign-ins, `.zhistory`, `.viminfo`,
  password managers and `*.kdbx`, snap and flatpak browsers, Chromium/Vivaldi/Opera/Arc, a mail profile, `.env` outside the task.
## 6. HIPAA - the search cards HELD, the query still leaves (HIGH)
- HELD (ran): `web_search`, the five search cards by `run_system` (`agenttools.py:1610`), Codex with a card (`harness.py:466`).
- **BROKEN (ran)**: `web_fetch` refuses one case-sensitive prefix (`webtools.py`, `fetch`): `http://`, uppercase, `:443`, the lite and api hosts,
  11 other engines and reader proxies all fetched, query in the address. No outbound address is scrubbed, so a host list cannot close it:
  scrub or refuse every fetch. Reader and scraper cards (read scope, no card) are handed a search address - `SEARCHERS` is five names (`webtools.py:12`).
- Open by design, owner's call: his own Codex (`card` None) searches live with a HIPAA card on (`harness.py:466`, pinned by `tests/test_webtools.py:149`);
  the shell's `curl` of a results page runs (`shellgate.py:25`). Read only: OpenCode's own `webfetch` stays on. The scrub keeps names, MRN, phone, address.
**Anything else widened?** Held (ran): a push hidden behind `&&` `;` a pipe, a here-doc, `eval`, `gh api -X POST`, `npm publish` still waits, same as base. Held (read): the `find_tools`
Connect card opens Taskuary's own Connections only. Not reviewed: MCP search servers, the Assistant and Advisor roads, resumed and ACP sessions.
