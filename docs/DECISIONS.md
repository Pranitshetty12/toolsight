# Decisions

Defaults chosen without asking, and why.

| # | decision | why |
|---|---|---|
| 1 | CPU build of PyTorch | The encoder is frozen and small (about 0.1 s a photo), the disk is nearly full, and the GPU is shared. |
| 2 | ResNet-18 from torchvision, pooled over three thirds of the edge | Small, released by torchvision, loadable without unpickling (converted once to safetensors). |
| 3 | Photos kept at half size, crops cut from them | Full photos are 5496 × 3672; the edge is still several hundred pixels long at half size. |
| 4 | Pair by time, not by the published join | 190 of 1563 published pairs that can be checked point to the recording one cut too early, almost all in sets 6, 8, 9 and 10. |
| 5 | A photo more than 20 minutes after the last recording is not paired | The tool may have cut unrecorded. |
| 6 | Two photos after one recording: only the first is paired | The second shows another insert (Set 17) or a cut that was not recorded. |
| 7 | Sampling rate 1651.6 Hz, not the timestamps | See DATA_CARD. Timestamps are filled in evenly. |
| 8 | Dead channels are missing data, not a reason to drop a tool | A dead channel is something a real machine has. |
| 9 | Cutting settings are banned model inputs | Almost every set has its own combination, so settings identify the tool. |
| 10 | Final tools drawn once by hash and not redrawn | See PREREGISTRATION: only one of them clearly wears past the limit. |
| 11 | XGBoost CPU package | Same reason as 1. |
| 12 | Python 3.12 | All libraries support it. |
| 13 | Second download connection | One connection gave about 2.5 MB/s. Two finished sooner and stayed polite. |
| 14 | Photo model: ridge (alpha 3000) on encoder stage 3 over the cutting two thirds of the edge, plus the OpenCV measurements | About 50 combinations of features and regressors were compared by leave-one-tool-out on eight development tools. They differ little (59 to 75 µm); this one is simple and near the front. The choice makes development numbers slightly optimistic. |
| 15 | No reference photo | Subtracting the tool's first photo, the way sensors use early cuts, did not help (61 to 67 µm). |
| 16 | Photo quality limits chosen from quality scores only | Scores of 3 or less are visibly out of focus. No wear value was looked at. |
| 17 | Fusion is also trained on states with silent sensors | The first gate run showed fusion failing badly (150 µm) with sensors silenced, because it had never seen that. |
| 18 | Kept fusion: the plain average | Preregistered rule: keep the simplest fusion that is not clearly worse. Average minus gated network is +5.9 µm, 95% interval -0.2 to 11.8 over nine tools, so it is not clearly worse (only just), and it is better on worn tools (-9.2, interval -21.4 to 4.8). The average uses the last photo moved on by how far the sensor estimate has moved since. |
| 19 | High-wear rule, written before the comparison was run | Pick the loss with the lowest worn-tool error for the kept fusion whose overall error is not clearly worse than squared loss (paired by tool). |
| 20 | Squared loss kept | Applying rule 19 to the average: weighting worn cuts lowers worn-tool error by 8.9 µm (5.6 to 12.3) but raises overall error by 5.7 (0.9 to 10.2); the asymmetric loss does the same on a smaller scale (worn -2.7, overall +2.7); the quantile loss lowers overall error (-2.4) and makes worn tools worse (+8.9). Nothing beats squared loss on worn tools without being clearly worse overall. Worn tools stay underestimated; the ranges and probabilities have to carry that, and it is reported. |
| 21 | ResNet-18 stays | DINOv2-small (frozen, safetensors) was tried on development tools after the first tables showed weak photo estimates: 58 to 62 µm against 62. No real gain, and a larger dependency. |
| 22 | A tuned caution factor for the look policy (post hoc) | Added after the first development tables. The rival rules (sensor threshold, cut number) had a knob tuned on training tools' costs and the look policy had none. It now has one, chosen on training tools only. The version without it is still reported. |
| 23 | Background removed before encoding | The patch maps showed the photo model being moved by the blurred background and the holder, which differ between camera setups. That is a shortcut. Everything but a band along the edge is now flattened before encoding, and every development number was computed again. The first gate and tables, before this fix, are in the history. |
| 24 | Decision 18 checked again after 23 | With the background removed, average minus gated network is +3.4 µm (-0.5 to 7.9). The average is still not clearly worse and stays. |
| 25 | `shap` package dropped | XGBoost computes the same exact tree SHAP values itself (`pred_contribs`), and they are what the sensor evidence shows. |
| 26 | Optuna used as a check, not in the pipeline | Twelve trials inside each fold's training tools, reported in RESULTS. Nested tuning of every inner fold would have cost twelve times the compute for a question the check answers. |
| 27 | Milestones M1 to M8 were committed straight to main | The brief asked for milestone branches with merge commits. Only the last milestone has one; CI ran on every push instead. This is a miss, recorded rather than rewritten. |
| 28 | Tuning helps and is not adopted | The check in 26 ran after the final tools were opened. Twelve Optuna trials inside each fold's training tools lower the sensor model's development error by 5.1 µm (1.6 to 8.4). Adopting it now would mean changing the model after the one final run, so the frozen model stays and this is written down as the first thing to do with new tools. It should have been run before freezing. |
| 29 | Renamed from Second Look to ToolSight after v1.0 | The preregistration and the original requirements keep the old name and paths, because the preregistration's hash is part of the final run's record. The split salt stays `second-look` so the final tools cannot change. |
