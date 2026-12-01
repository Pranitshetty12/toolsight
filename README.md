# Second Look

![A scrubber moves a tool photo, its sound and a wear range together. At cut 74 the shutter opens on a new photo and the range moves.](docs/media/second-look.webp)

Sensors listen to a cutting tool all the time. A camera can only look when the machine stops. Second Look fuses both
to say **keep cutting**, **take a photo**, **change the tool** or **can't tell**, and why. Then it tests, on tools it
never saw, whether that beats sensors alone, photos alone and a fixed schedule.

**It mostly does not, and the project says so.** The testing is stricter than the story.

## What was measured

Laboratory data from one machine (MATWI, KU Leuven). Nine development tools held out in turn, then five locked tools
opened once. Wear is in micrometers, as rated by an expert. Intervals are 95%, resampled by tool.

| question | development | five locked tools |
|---|---|---|
| error of cut number alone | 74.9 (51.2 to 101.9) | 96.6 (66.0 to 118.4) |
| error of sensors alone | 50.7 (36.3 to 67.9) | 72.0 (52.3 to 91.8) |
| error of photo alone | 61.4 (42.7 to 83.8) | 56.4 (39.6 to 75.1) |
| error of fusion (average, kept) | 50.0 (35.3 to 68.6) | 62.8 (48.4 to 77.0) |
| fusion minus cut number | −24.9 (−38.9 to −9.9) | −33.8 (−55.6 to −5.1) |
| fusion minus sensors | −0.7 (−6.5 to 4.7) | −9.2 (−22.0 to 3.4) |
| 90% range held the truth | 93% | **63%** |
| cost per tool: sensor alarm | 13.0 | 16.9 |
| cost per tool: look policy | 24.0 | 27.0 |

- **Fusion beats cut number, clearly. It does not clearly beat the sensors.** A wrong photo does make it worse
  (+15.6 µm), so it is really using the photos; they do not add enough.
- **Stopping to look did not pay.** At every cost setting tried, a plain sensor alarm or never looking was cheaper.
  Costs are assumptions, and you can change them in the app.
- **Worn tools are underestimated**, by 74 µm in development and 123 µm on the locked tools.
- **The ranges did not transfer.** Nine training tools are too few to say how wrong a tenth can be.
- **The warning target was missed** (85% recall at 70% precision): 84% recall at 24% precision in development. On the
  locked tools one tool wore out and almost none of its last ten cuts raised the alarm.
- **Tuning was left on the table.** A check run after the final tools were opened shows the sensor model would gain 5.1 µm
  (1.6 to 8.4) from tuning inside training tools. It was not adopted, because the one final run had been spent.
- On **Nonastreda**, a different machine and data set, fusion beat the best single source by 3.0 µm (0.6 to 5.4). Against
  cut number alone it gained 1.4, which could be zero (−3.1 to 6.4).

## What was found in the data

- **190 of 1563 published photo and recording pairs (12%) are off by one cut.** Second Look pairs by time.
- **The timestamps are not the clock.** They say about 1630 Hz; the cutter's rotation says 1651.6 Hz in 13 of 16 sets.
  Set 15 turned at 2865 rev/min, not the published 2547.
- Vertical force is stuck or constant in all of sets 5 and 11 and half of set 4. Set 3 has no working force channel.
- The first photo model was partly looking at the **blurred background**. Patch maps exposed it, the background was
  removed, and every number was computed again. After the fix the maps fail their own sanity test, so they are hidden.

## Run it

```
docker compose up --build
```

Then open http://localhost:8000. It starts on the sample in this repository: every decision of 14 tools with their
photos and sounds, a PostgreSQL database and the API. CI runs exactly this on every push.

To work on it: `cd engine && uv sync && uv run secondlook --help`, and `cd web && npm ci && npm run dev`.
To rebuild from the raw data (19 GB): `python -m secondlook.ingest.download matwi`, then `secondlook ingest 1 2 ... 17`.

## How it is kept honest

- Split by tool. Final tools were chosen by a hash of their number before any model existed, opened once, and logged.
- A leakage guard that training cannot bypass, and [seven rules broken on purpose](engine/tests/test_mutations.py) to
  prove the tests notice.
- Controls: another tool's photo, another stage's photo, no photo, silent sensors, shuffled labels, a planted leak.
- The browser and the engine decide separately; tests require identical decisions on every recorded run.
- The preregistration, its known weakness and every later change are written down.

## Read more

[Architecture](docs/ARCHITECTURE.md), [data card](docs/DATA_CARD.md), [model card](docs/MODEL_CARD.md),
[preregistration](docs/PREREGISTRATION.md), [evaluation log](docs/EVALUATION.md), [leakage](docs/LEAKAGE.md),
[decisions](docs/DECISIONS.md), [every table](docs/RESULTS.md), [threat model](docs/THREAT_MODEL.md), [design](docs/DESIGN.md),
[polish](docs/POLISH.md), [demo](docs/DEMO_SCRIPT.md), [interview questions](docs/INTERVIEW.md).

## Limits

One laboratory, one machine, one cutter geometry, 14 tools judged. Not a factory deployment. Decision support only: it
never controls a machine and never says a tool is safe.

Code: MIT. Photos, signals and features derived from MATWI: CC BY-SA 4.0, De Pauw, Jacobs and Goedemé, KU Leuven,
doi:10.48804/GK6LHH. Nonastreda: CC BY 4.0, doi:10.17632/m892d2wtzh.1.
