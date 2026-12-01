# Threat model

The service reads recorded data, accepts uploads to be checked, and stores reviews. It has no path to a machine.

| threat | what stops it | test |
|---|---|---|
| image bomb | size, file type by bytes, pixel count from the header before decoding | `test_image_bomb_is_refused_before_decoding` |
| zip bomb as CSV | only plain text, 16 MB, line length | `test_a_zip_renamed_to_csv_is_refused` |
| formula injection | recordings must be numbers; exports prefix risky cells | `test_no_cell_can_start_a_formula` |
| path traversal | archive members never extracted to their own path; tools are integers; static files only from `dist` | `test_paths_cannot_leave_the_web_folder` |
| SQL injection | bound parameters only; the one unbindable value (a password) must match a strict pattern | `test_injection_is_stored_as_text` |
| stolen app credentials | the app role can read, and add decisions, reviews and quarantine rows; nothing else | `test_app_role_can_add_reviews_but_not_change_or_delete` |
| corrupt or malicious model | hash is the name, safe formats, no pickle, no extra files | `test_a_pickle_is_never_opened`, `test_a_changed_file_is_refused` |
| bad model promoted | frozen checks; rollback checks its target | `test_rollback_never_makes_a_broken_version_live` |
| replayed request | unique request id, 409 on repeat | `test_a_review_is_stored_once` |
| flooding | bounded rate limit per client, bounded body size | `test_rate_limit_is_applied_to_uploads` |
| duplicated recordings | same bytes go to quarantine | `test_set_is_processed_once_and_bad_files_go_to_quarantine` |
| metadata in photos | re-encoded from pixels | `test_stored_photo_has_no_metadata` |
| script injection | content security policy allows the bundle and one hashed inline script | `test_every_answer_has_security_headers` |

Not covered: authentication (the sample listens on this computer only), a hostile database owner, denial of service
from many addresses, and side channels. Local compose passwords are defaults for a sample and must be changed to expose it.
