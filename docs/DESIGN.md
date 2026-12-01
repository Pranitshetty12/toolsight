# Design

Written before any interface code. The page has one job: say whether stopping to look is worth it, and
show why, so that a stranger gets the finding in ten seconds.

## Idea: the metrologist's bench

A granite surface plate, black ink, fine division marks, and one real microscope photo large enough to
see the edge. Engineers' blue, the dye used on surface plates to show where two faces touch, is the
colour of what the sensors heard. Nothing glows and nothing floats.

The memorable thing is a single instrument: **one scrubber that moves the photo, the sound trace and the
wear range together**. When a photo is taken the shutter opens, the real photo appears, and the range
visibly narrows, moves, or, when the photo was a poor guide, widens. Everything else stays quiet.

## Colour

Checked by `web/scripts/check-colors.mjs` in CI, in both themes, for normal and colour-blind vision.

| token | light | dark | used for |
|---|---|---|---|
| stone | `#d6d2c9` | `#1b1a18` | page |
| plate | `#e4e1da` | `#262420` | surfaces and charts |
| ink | `#171511` | `#efece5` | text, the fused estimate, the wear range |
| heard | `#2560ad` | `#5a8fe0` | what the sensors say |
| saw | `#00806a` | `#2f9e6e` | what the camera says |
| warn | `#c8371b` | `#e8603c` | past the limit, missed, false alarm. Nothing else. |

Colour is never the only carrier: sensors are a solid line with round ticks, the camera is a diamond, the
range is a hatched band, and worn is cross-hatched with a label.

## Type

B612, one family. It was drawn for aircraft instruments, to be read at a glance in poor light, which is
what a number on a shop floor needs. Figures are tabular. Display sizes are set tight, body at 1.5.

## Layout

Left-aligned. The finding is a sentence at reading size, not a headline with a kicker. Division marks along
the top edge of the instrument are a real scale: one mark per cut, longer every tenth, like a steel rule.

```
Second Look            Findings  Tools  Try it  Report  Mistakes  Data       theme
---------------------------------------------------------------------------------
Stop and look at tool 5: the sensors have moved and the last photo is 12 cuts old.
[real photo of the edge            ]  heard   210 um   ------o
[                                  ]  saw     150 um   <>
[                                  ]  together 120-290 um   |////|/////|
 |''''|''''|''''|''''|''''|''''|''''|''''|''''|  one mark per cut
 sound trace of this cut, air hatched out
 keep 6.2     look 4.9     change 11.0      what each choice is expected to cost
```

## Words

Plain verbs, sentence case. Four labels only: KEEP CUTTING, TAKE A PHOTO, CHANGE TOOL, CAN'T TELL. The words
safe, healthy, good and OK are never used for a tool. Costs are called assumptions wherever they appear.

## Motion

Only when something changed: the scrubber, the shutter, the range. Nothing draws while nothing moves; the
trace is drawn to a canvas only on change. With reduced motion, states swap without travelling.

## States

Loading keeps the instrument's outline. Empty says what would fill it. Errors say what happened and what to
do. CAN'T TELL is a full answer with a reason, drawn with an open range that runs off the scale.

## What was rejected

Card grids, gauges, a hero number, gradients, a dark neon dashboard, stock factory photos, a brass accent
(it cannot be told from the warning red by colour-blind readers: difference 2.5 against a floor of 6).
