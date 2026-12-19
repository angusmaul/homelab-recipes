# Run a window aircon on presence, spare solar and power prices

Home Assistant automations that cool one room with a window air conditioner: on when someone is in
and it's warm, a lower target on spare solar, a warmer one when power is dear, fan only when the
window is open or the home battery is empty. Written up in [My Study Is a Server Room, So We Gave
the Window Aircon a Brain](https://geekconsulting.au/writing/study-aircon-brain/).

## Status

As of 2026-12-19, after one week on one unit. **Seen live on the original:** start on arrival, off
after leaving, the solar and grid targets, a degree warmer on a price hold, fan only on an empty
battery and on an open window, and the compressor's stop time being recorded.
**Not proven:** a pre-cool of the empty room has not been recorded, and the never-heat rule has not
been triggered on the real unit. Three late changes have no live run on record: the gap between the
price hold's on and off prices (checked with forced values and a replay of one day's prices), the
15-minute rest counted from that stop time, and fan only stopping without the 30-minute minimum.
**Not run in this form:** this shared copy has never been run in Home Assistant. `helpers.yaml` is
written from the design, the price and battery flags in it replace a larger house-wide coordinator,
one link was removed (a pre-cool giving way to a solar-heated spa), and the never-heat rule also covers
`auto`, a mode the original unit doesn't report.

## Files

| File | What it is |
|---|---|
| `helpers.yaml` | Settings, the spare-solar sensor and its 10-minute average, and the price, battery and pre-cool flags |
| `aircon.yaml` | Eleven automations, copied from the deployed file with IDs replaced |
| `aircon_deploy.py` | Pushes `aircon.yaml` through HA's config API. Diff only unless you pass `--apply` |

## Requirements

- [Home Assistant](https://www.home-assistant.io/) (built on 2026.12.2).
- The aircon as a `climate` entity with `cool`, `fan_only` and `off`. The original is a Kogan window
  unit through [Tuya Local](https://github.com/make-all/tuya-local).
- A plug or meter that reports the aircon's power in W, for measuring only.
- Presence that sees someone sitting still (millimetre wave), a room temperature sensor and a window
  contact.
- Grid power, battery power and battery charge from one integration
  ([Tessie](https://www.home-assistant.io/integrations/tessie/) on the original), and an import price
  in $/kWh ([Amber Electric](https://www.home-assistant.io/integrations/amberelectric/)).
- Python 3 with PyYAML for the deploy script.

## Substitute these

| Placeholder | In | What it is | Example |
|---|---|---|---|
| `__AIRCON_CLIMATE__` | `aircon.yaml` | the aircon's climate entity | `climate.<aircon>` |
| `__ROOM_TEMP__` | both | room temperature, °C | `sensor.<room>_temperature` |
| `__PRESENCE_A__`, `__PRESENCE_B__` | `aircon.yaml` | presence binary sensors; the same one twice is fine | `binary_sensor.<room>_occupancy` |
| `__WINDOW_OPEN__` | `aircon.yaml` | window contact, `on` = open | `binary_sensor.<window>_contact` |
| `__BATTERY_SOC__` | both | battery charge, % | `sensor.<site>_percentage_charged` |
| `__BATTERY_RESERVE__` | both | battery reserve, % | `number.<site>_backup_reserve` |
| `__IMPORT_PRICE__` | both | import price, $/kWh | `sensor.<site>_general_price` |
| `__GRID_POWER__` | `helpers.yaml` | + import / - export | `sensor.<site>_grid_power` |
| `__BATTERY_POWER__` | `helpers.yaml` | + discharging / - charging | `sensor.<site>_battery_power` |
| `__AIRCON_POWER__` | `helpers.yaml` | the aircon's own draw, W | `sensor.<plug>_power` |

`grep -o "__[A-Z_]*__" *.yaml` lists every one left. The deploy script fills in `aircon.yaml` only, from
its `--set` values; edit `helpers.yaml` by hand.

## Assumptions that bite

- **Signs and units.** The formula assumes grid + import and battery + discharging, in kW (`k = 1000`).
  Solar + battery + grid should equal the house load at any moment; if not, a sign is flipped.
- **Don't cut the aircon's power at the plug.** That is hard on a running compressor.
- **The setpoint is in whole degrees.** A unit with half degrees needs the comparisons changed.
- **There is no season check.** With the battery empty and power dear, the fan starts as soon as someone
  is in, whatever the room temperature, and goes to cool once that clears. Turn `aircon_auto` off when
  you don't want cooling.
- **A lost presence sensor counts as empty**, and a lost window sensor counts as closed.

## Install

1. Substitute the placeholders in `helpers.yaml`, load it, and set every number except
   `aircon_commanded_temp` (the rules write that one). Without `initial:` they start at their minimum,
   and a price threshold of 0 reads as a permanent price hold.
2. Check the signs and units against live readings.
3. Dry run: `HA_URL=... HA_TOKEN=... python aircon_deploy.py --set __AIRCON_CLIMATE__=... --set ...`
4. Read the diff, then repeat with `--apply`. Two rules act on the unit from this moment, with the
   master switch off too: `aircon_keep_off` (window open, or override "keep off") and
   `aircon_never_heat`.
5. Turn on `input_boolean.aircon_auto` for the rest.

## Verify it works

- Walk in with the window shut and the room above the start temperature: cooling starts after about 3 minutes, and
  `input_select.aircon_reason` says `occupied`, not `manual`.
- Change the target on the remote: the reason becomes `manual` within about 5 minutes.
- Open the window while it's cooling: fan only after about a minute.
- Leave: it stops 20 minutes later, or once the cooling run has lasted 30, whichever is later. On
  plenty of spare solar it turns into a pre-cool instead.

## For AI agents

1. Discover the real entity IDs. Don't guess from these names.
2. Check units and signs against live readings before substituting.
3. Dry-run, show your user the diff, and only then apply.
4. Prove each action on the unit itself; a 200 from HA is not proof.
5. Never add a rule that sets `heat`, `heat_cool` or `auto`, or calls `climate.turn_on`.

## License

MIT. See [LICENSE](../LICENSE).
