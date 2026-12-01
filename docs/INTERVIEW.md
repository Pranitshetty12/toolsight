# Twenty hard questions

1. **Did fusion work?** Against cut number, yes (−24.9 µm, −38.9 to −9.9). Against sensors alone, not established (−0.7, −6.5
   to 4.7). `results/development.json`, `evaluate.py: wear_tables`.
2. **Then why keep it?** The rule was written first: keep the simplest fusion that is not clearly worse than the best one. That
   is the average. `PREREGISTRATION.md`, `DECISIONS.md` 18 and 24.
3. **How do you know it uses the photos?** Another tool's photo costs 15.6 µm, another stage's 8.9, with intervals above zero.
   `gate.py: swapped`.
4. **Why did coverage fall from 93% to 63%?** Ranges come from errors on eight training tools. The final tools were not like
   them: conformal ranges need exchangeable units, the unit is a tool, and nine is too few. `calibrate.py: _bands`.
5. **Why not redraw the final tools when you saw only one wears out?** Choosing a test by its labels is choosing the result. It is
   written down as a weakness instead. `PREREGISTRATION.md`.
6. **Where is the most likely leak?** Anything fitted once and reused across folds. Models are memoised by the exact set of tools,
   and asking about a tool in the key raises. `models.py: Lab.outputs`.
7. **Did you find one?** A shortcut, not a leak: the photo model used the blurred background. Patch maps showed it, `locate.isolate`
   removed it, everything was run again. `LEAKAGE.md`.
8. **Why is the cut-number baseline so weak here?** Cutting settings and material differ between sets, so the same cut number means
   anything from 30 to 300 µm. On Nonastreda, where they do not, it is nearly as good as fusion.
9. **How did you find the sampling rate?** Milling leaves peaks at multiples of the rotation frequency. Published speed divided by
   comb spacing gives 1651 Hz in 13 of 16 sets. `sensors/rate.py: comb_spacing`.
10. **How do you know the published pairs are wrong?** For 190 of them a later recording starts before the photo. `pairing.py: audit`.
11. **How is a photo priced?** Its cost plus the average, over nine possible outcomes, of the better of keep and change judged
    with a fresh photo's error. `policy.py: build_table, prices`.
12. **Why does a sensor alarm beat it?** It has one parameter tuned directly on cost. The policy goes through probabilities that
    underestimate worn tools. Its one tuned knob, caution, helps in development (47.1 to 24.0) and hurt on the final tools (18.0
    to 27.0).
13. **How do you know a hidden photo stays hidden?** Garbling every photo the policy did not take leaves its log unchanged.
    `test_policy_cannot_see_a_photo_it_did_not_take`. The database also refuses a prediction with a later photo.
14. **Why is the interval resampled by tool?** Cuts of one tool are nearly copies. Resampling rows would make nine tools look like
    757. `stats.py: tool_interval`.
15. **What did the high-wear losses buy?** Weighting: −7.1 µm on worn tools, +5.2 overall. Nothing improved worn tools without being clearly
    worse overall, so squared loss stayed, by a rule written first. `DECISIONS.md` 19 and 20.
16. **What does the app do with a dead channel?** Its features become missing, the trees have a path for missing, and each
    training cut is also shown with one channel removed. `sensors/features.py: true_health`, `models.py: _fit_base`.
17. **How do the browser and the engine agree?** The state table is rounded before either decides, and 18 unit tests replay every
    recorded run in TypeScript. `web/src/policy.test.ts`.
18. **What stops a malicious model file?** Its folder is named by its hash, formats are JSON and safetensors, extra files are refused,
    nothing is unpickled. `registry.py: load`.
19. **How do you know the tests would catch a mistake?** Seven rules are broken one at a time and the guarding test must fail.
    `tests/test_mutations.py`.
20. **What would you do next?** More tools before any new model: the error that matters is between tools. Then a per-tool calibration that updates
    after each photo, and a photo protocol with a verified scale.
