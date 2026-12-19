# The solver bridge

The shell of spec #253: the receiver (`bridge_server.py`, its docstring states
the HTTP API), the card's page modules (`*.mjs`), the loader userscript
(`penpa-bridge.user.js`). The one genre lives in `finders/ubahn/`.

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

`test_card.py` needs a one-time `npm ci --prefix finders/penpa_bridge`; it
names the command when the install is missing.
