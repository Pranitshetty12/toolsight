# Leakage

| risk | guard | test |
|---|---|---|
| a tool on both sides | models keyed by training tools; asking about one of them raises | `test_predicting_a_training_tool_is_refused` |
| the final tools | `Lab(final=...)` refuses to fit on them | `test_final_tools_are_locked` |
| scalers and fills fitted on all tools | everything is fitted inside `base(S)` | `test_changing_the_held_out_tool_does_not_change_the_models` |
| the future | early-cut reference and trailing means are recomputed with the future removed | `test_relative_features_use_only_the_past` |
| a hidden photo | a state has no row for a photo that was not taken; database check `no_future_photo` | `test_policy_cannot_see_a_photo_it_did_not_take` |
| shortcuts | banned column names: tool, set, file, time, index, crop position, slope, rotation, seconds cut, cutting settings | `test_banned_columns_are_refused` |
| the label itself | a column that ranks wear almost perfectly stops training | `test_planted_label_is_caught` |
| wrong pairs | pairing by time, never by the published join | `test_photo_gets_the_recording_just_before_it` |

Seven of these rules are broken on purpose in `tests/test_mutations.py`; each time, the test named for it must fail.

## A shortcut that got through, and how it was found

The first photo model looked at the whole crop. Patch maps showed that covering the blurred background on the left
moved the estimate as much as covering the edge. The background and the holder differ between camera setups, so they
identify groups of tools. Everything but a band along the edge is now flattened before encoding
(`vision/locate.py: isolate`). The photo model did not get worse (62.7 to 61.4 µm), so it had not gained anything from
it on unseen tools, but it was not evidence about wear either.

## What remains

- OpenCV measurements were designed while looking at ten tools, three of which later became final tools.
- The photo model was chosen among about fifty variants on development tools, so development numbers are a little
  optimistic. The final tools are the check, and they were worse.
- The caution factor was added after the first development tables (DECISIONS 22).
- Insert grade and coating are visible in a photo. They are not banned, because a real camera sees them too.
