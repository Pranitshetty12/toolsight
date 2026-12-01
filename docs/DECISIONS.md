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
