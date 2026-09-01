# Flow Ring RK3588 touchscreen app

This is the on-device UI for a display attached to the RK3588. It shows the
live Ring connection, pairing, battery, firmware/profile, audio readiness,
missing effects, latest gesture/audio event, and the persisted
`performance`/`dj` bank selector.

The visual system follows the DB1plus HiFi UI direction: warm paper and ink,
hard two-pixel outlines, physical offset shadows, condensed display type,
catalog numbering, acid green for ready state, blue for system information,
and red for actionable failures. The Ring screen keeps the performance-facing
instrument density and does not introduce album artwork into status decisions.

The implementation deliberately stays out of the real-time gesture path:

```text
Ring -> BLE Gateway -> Audio Engine
                    -> Edge Agent <- loopback app server <- Chromium kiosk
```

The Python server binds only to `127.0.0.1`, serves static assets, and proxies
only these existing Edge Agent operations:

- `GET /v1/ring/status`
- `PUT /v1/ring/bank`

If `FLOW_RING_EDGE_TOKEN` is configured in
`/home/cat/cypher/deploy/cypher.env`, the server sends it as `X-Edge-Token`.
The token is never sent to browser JavaScript.

## Test

The proxy/server suite uses only the Python standard library:

```sh
python3 -m unittest discover -s tests -v
```

The Gate 4 browser suite drives the real page in Chromium and covers the
offline/retry display, bank saving state, successful persistence response, and
server-value rollback after a failed save:

```sh
npm ci
npx playwright install chromium
npm run test:browser
```

To reuse an installed Chrome/Chromium executable instead of downloading the
Playwright browser, set `FLOW_RING_BROWSER_EXECUTABLE` to its absolute path.
Set `FLOW_RING_TEST_PYTHON` when `python3` is not the desired interpreter.

## Install on RK3588

The target paths match the existing RK deployment owned by user `cat`:

```sh
sudo sh ./install.sh
curl -fsS http://127.0.0.1:8765/health
```

The server starts immediately as `flow-ring-app.service`. The Chromium kiosk
autostart entry takes effect at the next GNOME login. To open it in the current
desktop session without logging out:

```sh
chromium-browser --kiosk --app=http://127.0.0.1:8765 \
  --no-first-run --disable-session-crashed-bubble --disable-infobars
```

The UI polls every two seconds for display only. Closing Chromium has no effect
on Ring gesture playback. Failed bank saves re-read status and restore the bank
actually held by the Gateway.
