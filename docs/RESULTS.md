# Results

Rebuilt by `secondlook report` from `results/*.json`. Costs are assumptions.

## Gate (development tools)

| check | passed |
|---|---|
| photo of another tool hurts | yes |
| photo of another stage hurts | yes |
| both hurt the kept average | yes |
| blank photo hurts | yes |
| shuffled labels remove skill | yes |
| planted leak is caught | yes |

| model | error µm | worn tools |
|---|---|---|
| mean | 78.8 (56.5 to 105.0) | 104.3 (72.4 to 143.5) |
| cut number | 74.9 (51.2 to 101.9) | 89.4 (54.5 to 133.6) |
| sensors | 50.7 (36.3 to 67.9) | 71.6 (46.6 to 100.2) |
| photo | 61.4 (42.7 to 83.8) | 88.7 (54.6 to 124.5) |
| opencv | 78.5 (53.1 to 103.5) | 98.6 (73.8 to 125.4) |
| average | 50.0 (35.3 to 68.6) | 75.8 (52.2 to 102.1) |
| late fusion | 47.7 (32.5 to 66.4) | 84.2 (66.2 to 105.0) |
| late fusion + cut | 46.3 (31.3 to 65.4) | 76.0 (55.3 to 101.9) |
| gated network | 46.6 (29.8 to 66.7) | 80.5 (56.8 to 108.2) |
| control: other tool (average) | 65.6 (48.8 to 86.6) | 90.6 (71.0 to 119.1) |
| control: other stage (average) | 58.9 (42.4 to 78.8) | 92.4 (72.9 to 113.6) |

| difference | µm |
|---|---|
| late fusion - sensors | -3.0 (-11.2 to 5.0) |
| late fusion - cut number | -27.1 (-42.9 to -11.5) |
| late fusion - average | -2.3 (-6.8 to 2.4) |
| average - sensors | -0.7 (-6.5 to 4.7) |
| photo - cut number | -13.4 (-33.6 to 9.2) |
| sensors - cut number | -24.2 (-39.7 to -7.5) |
| photo - opencv | -17.1 (-40.2 to 4.3) |
| late fusion + cut - late fusion | -1.4 (-5.1 to 2.0) |
| gated network - late fusion | -1.1 (-4.9 to 2.5) |
| control: other tool - late fusion | 20.5 (16.9 to 24.0) |
| control: other stage - late fusion | 11.6 (4.2 to 22.1) |
| late fusion, no photo - late fusion | 12.1 (6.3 to 18.0) |
| control: silent sensors - late fusion | 29.7 (10.1 to 51.9) |
| average - gated network | 3.4 (-0.5 to 7.9) |
| control: other tool (average) - average | 15.6 (10.5 to 20.7) |
| control: other stage (average) - average | 8.9 (5.1 to 13.5) |
| average, old photo - average | 3.1 (-2.7 to 8.4) |

Shuffled labels: {'mean': 73.2, 'sensors': 71.7, 'photo': 70.2, 'late fusion': 71.8}.

## Development tools, held out in turn

Tools 2, 3, 4, 5, 8, 11, 12, 13, 16; seeds [0, 1, 2, 3, 4]; 757 photos.

Mean absolute error in µm, 95% interval over tools.

| estimate | all photos | worn (>= 200) | not worn | bias on worn |
|---|---|---|---|---|
| cut number | 74.9 (51.2 to 101.9) | 89.4 (54.5 to 133.6) | 49.3 (32.5 to 67.3) | -87.4 |
| opencv | 78.5 (53.1 to 103.5) | 98.6 (73.8 to 125.4) | 74.8 (43.2 to 109.1) | -65.7 |
| photo | 61.4 (42.7 to 83.8) | 88.7 (54.6 to 124.5) | 45.3 (31.2 to 61.6) | -87.2 |
| sensors | 50.7 (36.3 to 67.9) | 71.6 (46.6 to 100.2) | 47.3 (29.0 to 70.3) | -61.2 |
| average | 50.0 (35.3 to 68.6) | 75.8 (52.2 to 102.1) | 38.8 (32.4 to 45.2) | -74.2 |
| late fusion | 47.7 (32.5 to 66.4) | 84.2 (66.2 to 105.0) | 34.5 (26.6 to 44.2) | -66.1 |
| no photo | 50.7 (36.3 to 67.9) | 71.6 (46.6 to 100.2) | 47.3 (29.0 to 70.3) | -61.2 |
| old photo | 53.1 (38.0 to 70.0) | 80.3 (57.0 to 104.1) | 44.7 (33.2 to 59.8) | -76.4 |

| difference | µm |
|---|---|
| average - cut number | -24.9 (-38.9 to -9.9) |
| average - sensors | -0.7 (-6.5 to 4.7) |
| average - photo | -11.4 (-22.7 to -2.2) |
| average - late fusion | 2.3 (-2.4 to 6.8) |
| average - opencv | -28.5 (-49.7 to -9.0) |

| wear type | photos | tools | cut number | opencv | photo | sensors | average | late fusion |
|---|---|---|---|---|---|---|---|---|
| adhesion | 69 | 5 | 94.3 | 95.5 | 75.2 | 82.1 | 76.2 | 86.6 |
| flank_wear | 425 | 8 | 77.1 | 79.1 | 65.7 | 47.8 | 50.9 | 49.5 |
| flank_wear+adhesion | 263 | 4 | 56.7 | 86.2 | 64.1 | 55.3 | 47.8 | 47.4 |

| tool | photos | cut number | opencv | photo | sensors | average | late fusion |
|---|---|---|---|---|---|---|---|
| 2 | 95 | 63.8 | 102.0 | 38.8 | 35.3 | 34.9 | 36.7 |
| 3 | 103 | 78.9 | 67.3 | 62.2 | 83.1 | 66.0 | 57.8 |
| 4 | 99 | 73.0 | 47.0 | 39.3 | 37.9 | 36.2 | 23.7 |
| 5 | 61 | 162.5 | 130.1 | 126.2 | 104.3 | 114.5 | 107.6 |
| 8 | 100 | 86.6 | 15.4 | 26.1 | 38.1 | 30.6 | 24.0 |
| 11 | 100 | 56.2 | 59.4 | 35.1 | 31.8 | 29.8 | 36.2 |
| 12 | 50 | 100.7 | 113.2 | 92.9 | 53.4 | 64.6 | 74.2 |
| 13 | 50 | 20.8 | 42.5 | 83.0 | 25.4 | 32.8 | 27.0 |
| 16 | 99 | 31.1 | 129.7 | 49.1 | 46.8 | 40.4 | 42.1 |

Every seed.

| seed | cut number | opencv | photo | sensors | average | late fusion |
|---|---|---|---|---|---|---|
| 0 | 74.85 | 78.51 | 61.41 | 52.66 | 51.12 | 54.02 |
| 1 | 74.85 | 78.51 | 61.41 | 49.26 | 48.91 | 43.56 |
| 2 | 74.85 | 78.51 | 61.41 | 50.99 | 49.77 | 44.32 |
| 3 | 74.85 | 78.51 | 61.41 | 51.35 | 50.08 | 47.89 |
| 4 | 74.85 | 78.51 | 61.41 | 49.2 | 50.03 | 48.73 |

Coverage of the 90% range.

| readings | with photo | no photo | tools |
|---|---|---|---|
| all | 0.933 (0.865 to 0.981) | 0.864 (0.75 to 0.961) | 9 |
| worn | 0.904 (0.831 to 0.959) | 0.757 (0.514 to 0.94) | 8 |
| not worn | 0.939 (0.88 to 0.983) | 0.839 (0.632 to 0.988) | 9 |

| warning | recall | precision | crossed | missed | false alarms per tool |
|---|---|---|---|---|---|
| photo every cut, limit 200, horizon 10 | 0.842 (0.545 to 1.0) | 0.237 (0.142 to 0.37) | 7 | 0.4 | 23.2 |
| photo every cut, limit 200, horizon 5 | 0.838 (0.55 to 0.996) | 0.138 (0.083 to 0.218) | 7 | 0.6 | 24.4 |
| photo every cut, limit 200, horizon 20 | 0.815 (0.545 to 0.981) | 0.371 (0.215 to 0.579) | 7 | 0.0 | 22.4 |
| photo every cut, limit 150, horizon 10 | 0.883 (0.661 to 1.0) | 0.281 (0.212 to 0.392) | 9 | 1.0 | 24.9 |
| photo every cut, limit 300, horizon 10 | 0.897 (0.745 to 1.0) | 0.128 (0.0 to 0.254) | 3 | 0.0 | 22.4 |
| no photos, limit 200, horizon 10 | 0.857 (0.5 to 1.0) | 0.248 (0.147 to 0.392) | 7 | 1.0 | 22.2 |
| no photos, limit 200, horizon 5 | 0.857 (0.5 to 1.0) | 0.142 (0.086 to 0.226) | 7 | 1.0 | 24.1 |
| no photos, limit 200, horizon 20 | 0.786 (0.497 to 0.99) | 0.39 (0.236 to 0.578) | 7 | 0.4 | 19.9 |
| no photos, limit 150, horizon 10 | 0.772 (0.541 to 0.947) | 0.284 (0.198 to 0.447) | 9 | 1.0 | 21.4 |
| no photos, limit 300, horizon 10 | 0.891 (0.673 to 1.0) | 0.112 (0.0 to 0.252) | 3 | 0.0 | 25.9 |

| rule | cost per tool | photos per tool | worn cuts per tool | unused cuts per tool | worn tools missed |
|---|---|---|---|---|---|
| perfect hindsight | 0.0 (0.0 to 0.0) | 0.0 | 0.0 | 0.0 | 0.0 |
| sensor threshold | 13.0 (6.6 to 20.4) | 0.0 | 0.0 | 25.7 | 0.2 |
| random looks | 20.4 (12.2 to 30.7) | 3.2 | 0.6 | 29.9 | 0.2 |
| every 10th cut | 21.1 (13.1 to 31.7) | 3.1 | 0.6 | 31.5 | 0.2 |
| never look | 23.2 (10.0 to 41.0) | 0.0 | 2.4 | 27.4 | 0.8 |
| look policy | 24.0 (13.6 to 38.0) | 5.1 | 1.3 | 27.4 | 0.6 |
| cut number | 44.4 (19.5 to 85.3) | 0.0 | 5.4 | 45.2 | 1.0 |
| look policy, no caution | 47.1 (23.6 to 71.7) | 10.1 | 8.2 | 8.3 | 5.8 |
| always look | 57.8 (35.8 to 80.4) | 38.1 | 1.3 | 29.1 | 0.6 |

| look policy minus | cost |
|---|---|
| always look | -33.8 (-54.9 to -14.4) |
| cut number | -20.4 (-66.5 to 10.9) |
| every 10th cut | 2.8 (-0.9 to 7.4) |
| look policy, no caution | -23.1 (-42.4 to -4.5) |
| never look | 0.8 (-14.1 to 12.6) |
| perfect hindsight | 24.0 (13.6 to 38.0) |
| random looks | 3.5 (0.3 to 7.8) |
| sensor threshold | 10.9 (5.8 to 19.4) |

| cost changed | value | look policy | best rival | policy wins |
|---|---|---|---|---|
| early_cut | 0.1 | 6.8 | sensor threshold 3.0 | no |
| early_cut | 0.25 | 10.5 | sensor threshold 7.1 | no |
| early_cut | 0.5 | 20.6 | sensor threshold 14.2 | no |
| early_cut | 1.0 | 44.0 | never look 27.8 | no |
| early_cut | 2.0 | 88.6 | sensor threshold 52.7 | no |
| photo | 0.25 | 19.0 | sensor threshold 14.2 | no |
| photo | 0.5 | 19.2 | sensor threshold 14.2 | no |
| photo | 1.0 | 20.6 | sensor threshold 14.2 | no |
| photo | 2.0 | 20.9 | sensor threshold 14.2 | no |
| photo | 4.0 | 23.2 | sensor threshold 14.2 | no |
| photo | 8.0 | 22.8 | sensor threshold 14.2 | no |
| worn_cut | 1.0 | 27.7 | sensor threshold 13.2 | no |
| worn_cut | 2.0 | 20.4 | never look 13.9 | no |
| worn_cut | 4.0 | 20.6 | sensor threshold 14.2 | no |
| worn_cut | 8.0 | 21.2 | sensor threshold 14.2 | no |
| worn_cut | 16.0 | 24.4 | sensor threshold 15.0 | no |

## Locked tools, opened once

Tools 7, 9, 10, 14, 15; seeds [0, 1, 2, 3, 4]; 497 photos.

Mean absolute error in µm, 95% interval over tools.

| estimate | all photos | worn (>= 200) | not worn | bias on worn |
|---|---|---|---|---|
| cut number | 96.6 (66.0 to 118.4) | 67.5 (38.0 to 97.0) | 96.8 (66.6 to 118.5) | -67.5 |
| opencv | 63.8 (37.9 to 89.7) | 151.1 (131.4 to 170.8) | 61.2 (37.7 to 83.8) | -151.1 |
| photo | 56.4 (39.6 to 75.1) | 113.0 (70.6 to 155.3) | 54.3 (36.8 to 72.9) | -113.0 |
| sensors | 72.0 (52.3 to 91.8) | 132.3 (112.4 to 152.2) | 70.3 (52.3 to 88.4) | -132.3 |
| average | 62.8 (48.4 to 77.0) | 122.6 (91.5 to 153.8) | 60.4 (45.8 to 74.9) | -122.6 |
| late fusion | 51.7 (29.1 to 73.5) | 140.9 (108.7 to 173.1) | 49.2 (28.0 to 68.5) | -140.9 |
| no photo | 72.0 (52.3 to 91.8) | 132.3 (112.4 to 152.2) | 70.3 (52.3 to 88.4) | -132.3 |
| old photo | 65.6 (49.4 to 81.7) | 116.3 (84.1 to 148.5) | 64.1 (48.0 to 80.1) | -116.1 |

| difference | µm |
|---|---|
| average - cut number | -33.8 (-55.6 to -5.1) |
| average - sensors | -9.2 (-22.0 to 3.4) |
| average - photo | 6.4 (-3.8 to 16.8) |
| average - late fusion | 11.0 (-4.2 to 22.3) |
| average - opencv | -1.0 (-34.6 to 32.6) |

| wear type | photos | tools | cut number | opencv | photo | sensors | average | late fusion |
|---|---|---|---|---|---|---|---|---|
| adhesion | 82 | 5 | 73.1 | 60.7 | 47.0 | 57.9 | 50.5 | 47.6 |
| flank_wear | 415 | 5 | 99.9 | 59.2 | 57.4 | 71.3 | 62.7 | 50.5 |

| tool | photos | cut number | opencv | photo | sensors | average | late fusion |
|---|---|---|---|---|---|---|---|
| 7 | 100 | 118.7 | 36.6 | 60.6 | 46.9 | 53.6 | 30.5 |
| 9 | 100 | 89.9 | 93.3 | 26.2 | 46.6 | 36.3 | 13.8 |
| 10 | 100 | 120.2 | 60.1 | 58.7 | 100.1 | 79.4 | 73.5 |
| 14 | 148 | 114.0 | 28.0 | 90.0 | 74.4 | 81.7 | 61.3 |
| 15 | 49 | 40.0 | 101.0 | 46.6 | 92.2 | 63.0 | 79.7 |

Every seed.

| seed | cut number | opencv | photo | sensors | average | late fusion |
|---|---|---|---|---|---|---|
| 0 | 96.57 | 63.81 | 56.42 | 71.07 | 62.31 | 52.73 |
| 1 | 96.57 | 63.81 | 56.42 | 68.69 | 61.11 | 47.89 |
| 2 | 96.57 | 63.81 | 56.42 | 74.5 | 64.01 | 52.49 |
| 3 | 96.57 | 63.81 | 56.42 | 72.37 | 62.93 | 54.48 |
| 4 | 96.57 | 63.81 | 56.42 | 73.52 | 63.58 | 51.15 |

Coverage of the 90% range.

| readings | with photo | no photo | tools |
|---|---|---|---|
| all | 0.626 (0.368 to 0.876) | 0.635 (0.36 to 0.91) | 5 |
| worn | 0.364 (0.0 to 0.729) | 0.05 (0.0 to 0.1) | 2 |
| not worn | 0.638 (0.369 to 0.901) | 0.646 (0.381 to 0.91) | 5 |

| warning | recall | precision | crossed | missed | false alarms per tool |
|---|---|---|---|---|---|
| photo every cut, limit 200, horizon 10 | 0.018 (0.018 to 0.018) | 0.002 (0.0 to 0.065) | 1 | 0.8 | 23.0 |
| photo every cut, limit 200, horizon 5 | 0.0 (0.0 to 0.0) | 0.0 (0.0 to 0.0) | 1 | 1.0 | 19.6 |
| photo every cut, limit 200, horizon 20 | 0.229 (0.229 to 0.229) | 0.033 (0.0 to 0.5) | 1 | 0.0 | 28.1 |
| photo every cut, limit 150, horizon 10 | 0.82 (0.6 to 1.0) | 0.053 (0.0 to 0.141) | 2 | 0.0 | 58.9 |
| photo every cut, limit 300, horizon 10 | not applicable | 0.0 (0.0 to 0.0) | 0 | 0.0 | 6.7 |
| no photos, limit 200, horizon 10 | 0.0 (0.0 to 0.0) | 0.0 (0.0 to 0.0) | 1 | 1.0 | 25.2 |
| no photos, limit 200, horizon 5 | 0.0 (0.0 to 0.0) | 0.0 (0.0 to 0.0) | 1 | 1.0 | 19.8 |
| no photos, limit 200, horizon 20 | 0.0 (0.0 to 0.0) | 0.0 (0.0 to 0.0) | 1 | 1.0 | 33.6 |
| no photos, limit 150, horizon 10 | 0.55 (0.0 to 1.0) | 0.035 (0.0 to 0.072) | 2 | 1.0 | 61.1 |
| no photos, limit 300, horizon 10 | not applicable | 0.0 (0.0 to 0.0) | 0 | 0.0 | 6.8 |

| rule | cost per tool | photos per tool | worn cuts per tool | unused cuts per tool | worn tools missed |
|---|---|---|---|---|---|
| perfect hindsight | 0.0 (0.0 to 0.0) | 0.0 | 0.0 | 0.0 | 0.0 |
| sensor threshold | 16.9 (1.9 to 37.3) | 0.0 | 2.8 | 11.3 | 1.0 |
| look policy, no caution | 18.0 (4.1 to 37.6) | 6.8 | 2.8 | 0.0 | 1.0 |
| never look | 23.8 (7.6 to 41.6) | 0.0 | 2.8 | 25.3 | 1.0 |
| look policy | 27.0 (8.2 to 46.1) | 11.2 | 2.8 | 9.2 | 1.0 |
| random looks | 27.9 (12.2 to 43.8) | 10.4 | 2.6 | 13.8 | 1.0 |
| every 10th cut | 30.2 (12.6 to 49.0) | 7.8 | 2.8 | 22.4 | 1.0 |
| cut number | 39.6 (21.0 to 57.3) | 0.0 | 0.0 | 79.2 | 0.0 |
| always look | 101.6 (95.3 to 107.6) | 82.8 | 2.2 | 19.6 | 0.8 |

| look policy minus | cost |
|---|---|
| always look | -74.6 (-93.6 to -52.9) |
| cut number | -12.6 (-32.6 to 18.6) |
| every 10th cut | -3.2 (-9.8 to 1.8) |
| look policy, no caution | 9.0 (1.4 to 20.0) |
| never look | 3.2 (-3.2 to 8.5) |
| perfect hindsight | 27.0 (8.2 to 46.1) |
| random looks | -0.8 (-5.2 to 2.4) |
| sensor threshold | 10.2 (2.7 to 20.3) |

| cost changed | value | look policy | best rival | policy wins |
|---|---|---|---|---|
| early_cut | 0.1 | 22.6 | cut number 8.4 | no |
| early_cut | 0.25 | 23.3 | sensor threshold 19.1 | no |
| early_cut | 0.5 | 27.8 | never look 17.3 | no |
| early_cut | 1.0 | 28.6 | never look 23.4 | no |
| early_cut | 2.0 | 65.0 | sensor threshold 12.0 | no |
| photo | 0.25 | 24.6 | never look 17.3 | no |
| photo | 0.5 | 19.9 | never look 17.3 | no |
| photo | 1.0 | 27.8 | never look 17.3 | no |
| photo | 2.0 | 35.4 | never look 17.3 | no |
| photo | 4.0 | 38.9 | never look 17.3 | no |
| photo | 8.0 | 48.0 | never look 17.3 | no |
| worn_cut | 1.0 | 19.4 | sensor threshold 3.0 | no |
| worn_cut | 2.0 | 22.2 | never look 11.7 | no |
| worn_cut | 4.0 | 27.8 | never look 17.3 | no |
| worn_cut | 8.0 | 39.0 | random looks 34.6 | no |
| worn_cut | 16.0 | 70.7 | cut number 42.1 | no |

Frozen by hash before opening: {"code": "bd84cfb0529ea14fd5f1ebd626a1e08bbdb3cd0d4e3ab53dafd249b3cb9c1a1e", "lock": "197aa54f8fa87199e178740c9059bfb2b3bce794942d0a8d4fb670980934eb07", "preregistration": "f6037441417bc692d7bd4aa90709b975a706e36355d135fd43c64f9274f93d4f", "split": "33ca6d67c8b5c6b03b24b7a59c9cd38c1e15513869d87fd1a015ab470ebe2424"}

## Unfamiliar material and tools

| trained on, tested on | tools | average µm | sensors | photo | coverage | can't tell |
|---|---|---|---|---|---|---|
| steel, tested on stainless | 3 | 41.7 (26.6 to 57.2) | 41.2 | 67.6 | 0.934 | 0.223 |
| stainless, tested on steel | 6 | 58.8 (38.2 to 83.6) | 66.1 | 54.9 | 0.921 | 0.14 |
| all nine, tested on set 1 (cutting settings are not recorded) | 1 | 27.4 (27.4 to 27.4) | 31.2 | 28.5 | 0.973 | 0.99 |
| all nine, tested on set 6 (feed was changed during the run) | 1 | 73.4 (73.4 to 73.4) | 99.1 | 47.7 | 0.717 | 0.452 |
| all nine, tested on set 17 (more than one insert: a photo shows one of them, the sensors hear all) | 1 | 48.0 (48.0 to 48.0) | 63.3 | 42.1 | 0.893 | 0.027 |

## Tuning

12 Optuna trials inside each fold's training tools. Tuned minus default sensor model: -5.1 (-8.4 to -1.6) µm.

## Nonastreda (never mixed with the numbers above)

The average is clearly better than photo alone: -3.0 µm, 95% interval -5.4 to -0.6 over 10 tools, 512 samples. Against cut number alone: -1.4 µm, -6.4 to 3.1.

| estimate | error µm | worn |
|---|---|---|
| cut number alone | 18.8 (12.9 to 27.7) | 24.6 |
| photo alone | 20.4 (15.6 to 26.3) | 24.4 |
| sensors alone | 20.5 (15.6 to 25.8) | 29.3 |
| fusion: average | 17.4 (13.3 to 22.6) | 22.6 |
| photo of another tool | 28.2 (24.2 to 33.6) | 37.1 |
