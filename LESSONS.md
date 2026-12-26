# Lessons

A lesson only counts when something stops the mistake next time. Each one therefore names its guard, and a
test checks that the guard exists. To add one, use the `pcb-retro` skill.

Guards are a test (`test:`), a contract table (`contract:`), or a statement a person signs (`sign:`).

| # | Lesson | Guard |
|---|---|---|
| 1 | A board can match its schematic perfectly and still be wrong. | test:test_crossed_connector_that_kicad_passes |
| 2 | One typo in `.kicad_dru` switches off every custom rule, and DRC still passes. | test:test_typo_kills_every_custom_rule |
| 3 | A rule whose condition matches nothing looks the same as a rule that is met. | test:test_rule_that_matches_nothing |
| 4 | A missing file can make a check pass. "Could not check" must never count as a pass. | test:test_missing_files_are_not_a_pass |
| 5 | A silenced check stays silent for the next mistake too. | test:test_silenced_check |
| 6 | An exception that is no longer needed will hide something later. | test:test_accept_needs_a_real_match |
| 7 | The symbol's pin numbers must be compared with the datasheet for the package you bought. | test:test_pinout_against_datasheet |
| 8 | Pin names on a symbol are somebody's transcription. Two people should agree with the datasheet. | sign:pinout |
| 9 | Pull-up values have a lower and an upper limit, set by the rail, speed and bus capacitance. | contract:i2c |
| 10 | A decoupling capacitor on the right net but far from the pin does little. | contract:decouple |
| 11 | Unused and strap pins need a decision, not silence. | contract:nc |
| 12 | No software knows which way round your cable is. | sign:connectors |
| 13 | A review of an older version is not a review. | test:test_release |
| 14 | If the first power-up was not planned, the test points are missing. | sign:bringup |
