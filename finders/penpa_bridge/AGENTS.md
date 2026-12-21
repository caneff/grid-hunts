# The solver bridge

The shell of spec #253: the receiver (`bridge_server.py`, its docstring states
the HTTP API), the card's page modules (`*.mjs`; `view.mjs` says where the card sits), the loader userscript
(`penpa-bridge.user.js`). The one genre lives in `finders/ubahn/`.

A change to the loader needs a higher `@version`, or Tampermonkey never takes
it. `docs/research/2026-12-16-ubahn-slow-thermo/ubahn-bridge.user.js` is a
frozen copy of version 5 that moves an installed old loader here; leave it.

A running receiver restarts itself, when idle, once a Python source it loaded
changes, so a merge needs no restart by hand. Two cases still do: it does not
resync the environment (a change to `uv.lock`), and while the new code does not
load (its own script moved or deleted, say) it keeps serving the old and prints
why.

## Install the receiver's service and link

Once per box, by hand, from the primary checkout (`~/src/grid-hunts`, which
the unit runs). No suite does it.

```
cd ~/src/grid-hunts && systemctl --user link "$PWD/finders/penpa_bridge/penpa-bridge.service" && reg.exe import "$(wslpath -w finders/penpa_bridge/penpa-bridge-protocol.reg)"
```

The first part installs the systemd user unit; the second adds the
`penpa-bridge://` link for the Windows user, which the card's **Start server**
opens. Chrome asks before it opens the link. By hand instead:
`systemctl --user start penpa-bridge`.

## Card tests

`card.browser.mjs` runs the card in two pinned penpa-edit commits
(`package.json`): one whose desk has `addCard`, where it is a desk card, and
the last one without, where it floats. `test_card.py` needs `npm ci --prefix finders/penpa_bridge`
run once in the primary checkout, whose install every worktree uses; it names
the command when the install is missing. Only a branch that changes
`package-lock.json` installs its own.
