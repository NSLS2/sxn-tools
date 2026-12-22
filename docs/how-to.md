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

**Live devices, local Tiled** — for testing, add `--local-tiled` to start a local Tiled catalog instead of the facility one. Devices stay live, and run documents go to the temporary local catalog (readable with `c`) and are not uploaded:

```bash
BS_PROFILE=collection pixi run start --local-tiled
```

**At the beamline** — from your configured beamline shell, start with live hardware:

```bash
BS_PROFILE=collection BS_MOCK=0 pixi run start
```

At the IPython prompt, check the displayed proposal before collecting data. `connections.connected` shows which devices are available. Type `exit` to leave.
