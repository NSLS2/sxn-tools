# Start a session

With [Pixi](https://pixi.sh/) installed, open a terminal in the `sxn-tools` checkout. If you don’t have a checkout yet:

```bash
git clone https://github.com/NSLS2/sxn-tools.git
cd sxn-tools
```

**Off the beamline** — start with simulated devices and a temporary catalog:

```bash
BS_PROFILE=collection pixi run start --mock
```

**At the beamline** — from your configured beamline shell, start with live hardware:

```bash
BS_PROFILE=collection BS_MOCK=0 pixi run start
```

At the IPython prompt, check the displayed proposal before collecting data. `connections.connected` shows which devices are available. Type `exit` to leave.
