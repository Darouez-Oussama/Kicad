# Lessons

A lesson only counts when something stops the mistake next time. Each one therefore names its guard, and a
test checks that the guard exists. To add one, use the `pcb-retro` skill.

Guards are a test (`test:`), a check in every `boardc build` (`gate:`), a contract table (`contract:`), or a statement a person signs (`sign:`).
Lessons 15 to 36 come from about a month of generated boards. The details are in [keep and drop](docs/keep-and-drop.md).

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
| 15 | Moving on with a failed calculation is how boards run hot. A limit outside its range stops the build. | test:test_failed_calculation_stops_the_board |
| 16 | A pin nobody decided about ends up floating. | test:test_every_pin_needs_a_decision |
| 17 | An encoder needs channel 1 and 2 of one timer that has an encoder interface, not any two timer pins. | test:test_encoder_needs_one_timer_with_an_encoder_interface |
| 18 | Two peripherals can look free on paper and still want the same pin or timer. | test:test_two_functions_never_share_a_pin_or_timer |
| 19 | A signal that leaves the chip on the wrong side crosses all its neighbours. Choose pins with the placement. | test:test_pins_leave_on_the_side_of_their_connector |
| 20 | Last unroutable nets are a placement fault. More router time does not fix them. | gate:Design rules, zones refilled, schematic parity |
| 21 | A four-layer board can be two layers in the file. Read the file that will be ordered. | gate:The file really has the ordered layers |
| 22 | A rail can pass DRC and lose a tenth of its voltage in thin copper. | gate:voltage drop |
| 23 | One via can carry a whole supply without anyone noticing. | gate:busiest via |
| 24 | JLCPCB often numbers the anode of an LED as pin 1. Matching positions would mount it backwards. | test:test_led_with_reversed_numbers |
| 25 | JLCPCB's footprint is an independent witness for package, pin 1 and rotation. | test:test_wrong_package_is_found |
| 26 | A capacitor's rating must cover the surge, not the nominal voltage. | test:test_capacitor_rating |
| 27 | A crossed wire hides behind a resistor or a buffer. Test from connector to chip function. | test:test_crossed_wires_are_found |
| 28 | An open circuit in the copper solution is a failure, not a zero drop. | test:test_open_circuit_is_an_error_not_a_pass |
| 29 | A fast track over a gap in its plane radiates. | gate:return path |
| 30 | An order code from memory was a 3.3 V zener where 12 V was meant. Its pads fitted perfectly. Read the name behind every code. | test:test_order_code_identity |
| 31 | "0.3 mm via" and "1.0 mm text" are prices and promises of a particular fab. Read its page, not a forum. | gate:Design rules, zones refilled, schematic parity |
| 32 | The receive direction of a clocked bus can have 10 ns to spare while the transmit direction has 1. Calculate both. | test:test_rmii_length_limit |
| 33 | A TVS in front of the reverse-polarity MOSFET blows the fuse that the MOSFET would have saved. | test:test_reversed_source_is_blocked |
| 34 | BOOT1 shares PB2 on several STM32 families. Floating, it can defeat the bootloader. | test:test_boot1_is_held |
| 35 | Half-duplex receivers let go of their output while the board transmits. Hold the line. | test:test_rs485_receive_line_never_floats |
| 36 | All checks were green when a careful reading found lessons 33 to 35. Review circuits against datasheets, in a fresh session. | sign:schematic |
| 37 | "Fully routed" was the only thing a placement had to prove, and one such board lost too much voltage and ran a pair 9 mm too long. Judge the finished copper before you accept the placement. | test:test_a_placement_that_breaks_a_limit_is_not_accepted |
| 38 | Two bends within a tenth of a millimetre brought a pair 7 µm too close. A referee that did not draw the copper found it. | test:test_pair_keeps_its_gap_round_short_bends |
