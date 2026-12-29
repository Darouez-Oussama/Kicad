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
| 39 | Half the chips were missing from the pictures, and nobody could have seen one turned round. KiCad names 3D models that do not exist. | gate:Every part can be seen in the pictures |
| 40 | A reviewer who says "looks good" may not have looked. Plant a fault, and count only the reviews that find it. | test:test_a_round_that_misses_the_planted_fault_proves_nothing |
| 41 | "5 mA injected current, so no clamp is needed" was a rule from memory. The datasheet of this chip says 0 mA, and 30 V on an input would have put 9.4 V on a 4.0 V pin. | test:test_analog_inputs_are_clamped |
| 42 | A controller in reset can hold a whole CAN bus dominant through its pull-down. Pull TX up. | test:test_can_is_recessive_while_the_controller_is_in_reset |
| 43 | A termination that cannot be switched off is wrong on every board that is not at the end of the bus. A cable terminal needs a TVS. | test:test_bus_terminals_are_guarded_and_termination_can_be_switched_off |
| 44 | A limit of 120 mV made a 139 mV bus bias pass. The receiver is only sure above 200 mV. Check the limit as hard as the result, and prefer a part that needs no trick. | test:test_rs485_idle_level_is_above_the_receiver_threshold |
| 45 | Two chips on one reset line need the longer of two reset times. The Ethernet PHY wants 25 ms, the MCU gives 7. | test:test_phy_has_its_own_reset_and_its_crystal_a_resistor |
| 46 | A crystal's resistance from memory was 60 ohm. The listing says 80, and the oscillator had no margin left. | test:test_crystal_with_too_much_resistance_is_refused |
| 47 | A BOOT button promised a bootloader that no connector on that board could reach. | test:test_boot_button_only_where_it_leads_somewhere |
| 48 | A diode's leakage, or the pull-up of D+ through the ESD array, charges an open USB port. A host that finds voltage there does not switch on. | test:test_an_open_usb_port_is_empty |
| 49 | Solder mask is no insulation under a metal connector shell. | test:test_nothing_but_ground_under_a_metal_shell |
| 50 | A shorted motor lead takes a path that the current sensor does not see. A capacitor's voltage was checked, its ripple current was not. | test:test_motor_bridge_survives_its_surroundings |
| 51 | A fault that was drawn into the schematic but not into the copper was found by all 12 reviewers, because two papers disagreed. A test must look like the real thing. | test:test_a_turned_part_agrees_with_the_copper |
| 52 | One clean review is weak evidence: the first reviewers found 10 of 14 faults that were there. | test:test_two_clean_reviews_end_the_loop |
| 53 | Whoever made the fault must not be the one who dismisses it. | test:test_the_designer_cannot_call_a_serious_finding_wrong_alone |
| 54 | "Not checked" was written in every review and read by nobody. | test:test_what_nobody_could_check_is_said_aloud |
| 55 | A fault was fixed on the RS-485 board and left on two CAN boards, because fixing it would have reopened their reviews. A process must not reward silence. | test:test_a_real_fault_is_carried_to_boards_with_the_same_part |
| 56 | A fuse saves the wires, not the transistor: 6 ms to open, 100 us to live. Protection that has to be fast must not need firmware either. | test:test_motor_bridge_survives_its_surroundings |
| 57 | A 12 V TVS sat on a bus next to a 14.5 V supply terminal. Four reviewers found it independently, after two earlier ones had called it untidy. | test:test_a_bus_wire_may_touch_the_supply_beside_it |
| 58 | "Untidy" six times over is a limit that is missed on every board. When strangers keep pointing at the same thing, look again. Changing the part beat changing the resistors: the reset pin of an STM32 has no resistor to change. | test:test_buttons_carry_the_current_their_contacts_need |
| 59 | Two connectors side by side carry the same words. Look for a label beside its pin, not by its text. | test:test_labels_are_exchanged_at_the_right_one_of_two_neighbours |
| 60 | An answer "fixed" that happened to be true once is not fixed. The range of a connector along its edge was a starting point and not a rule, so a later build undid it. | test:test_a_connector_stays_in_its_range_of_the_edge |
| 61 | 10 uF in and 10 uF out is a habit, not a calculation. Behind a USB plug it is twice what the port has to charge. | test:test_a_usb_port_is_not_overloaded_at_plug_in |
| 62 | A result that is handed in twice must not count for somebody else. | test:test_the_same_file_is_not_booked_to_another_open_review |
| 63 | A claim about a terminal ("stands 24 V") holds only if everything on that wire was asked, not only the parts that are there to protect it. | test:test_everything_on_a_bus_terminal_stands_the_supply_beside_it |
| 64 | The tool said that two reviewers had missed a fault which both had described. A judge that compares words must know how people write. | test:test_a_fault_is_recognised_as_people_write_it |
| 65 | A surge clamp close to the terminal is not yet in the way of the surge: the track decides. | test:test_a_clamp_behind_the_chip_is_measured |
| 66 | All 23 serious faults that 44 reviews found were in the circuit, and the circuit was checked last. Finish it before anything is placed. | test:test_nobody_reviews_a_circuit_that_fails_on_the_bench |
| 67 | A live USB plug rings to 8.2 V. The regulator behind it stood 6.5 V, and six reviewers had left it open. | test:test_a_live_plug_against_a_regulator_for_six_volts |
| 68 | A board was placed and routed three times before a gate said that it was too hot. Watts over area had known it, to the kelvin. Ask first what no layout can change. | test:test_heat_is_judged_before_the_layout |
| 69 | How far a plug has to sit back from the edge was a number to remember, and a new plug forgot it. Compute it from its pads. | test:test_the_tabs_of_a_plug_stay_on_the_board |
| 70 | "The battery has 2 pins, so nothing can be mixed up" was written without trying it. A 2-pin plug goes into a wider socket of the same series. | test:test_a_battery_plug_in_a_wider_socket_of_its_series |
| 71 | The usual reverse-polarity MOSFET is held open by a charger behind it. The battery's own side has to decide. | test:test_a_battery_plug_with_exchanged_wires |
| 72 | "These two worst cases never meet" was wrong: a robot that drives on its USB cable has both. Write the states down and add them up, before you dismiss one. | test:test_heat_is_judged_before_the_layout |
| 73 | Six placements were routed that were all 1 to 2 K too hot. An estimate that takes a second sorts them out first, and says when none can work. | test:test_a_placement_that_gets_too_hot_is_not_routed |
| 74 | Misspelt names in the request test and a part whose shell has no number were reported after placing and routing. Neither needs any copper. | test:test_the_request_is_tested_before_the_layout |
| 75 | A better plug silently lost the names of its pins on the board. A change of a part is a change of everything that depends on its size. | test:test_plugs_that_a_person_wires_have_their_pins_named |
| 76 | "The datasheet does not say" is an answer: assume the worse case. A slide switch that bridges its contacts would have blown the battery fuse at the first switching off, and three reviewers had passed it. | test:test_a_slide_switch_that_bridges_its_contacts |
| 77 | Two reviewers of the finished board found no serious fault, and both saw that the hottest chips had no vias in their cooling pads. The rule had started at 2 mm, and these pads have 1.6. | test:test_warm_chips_have_vias_in_their_cooling_pads |
| 78 | A reviewer who missed the planted fault does not count, but was right about something nobody had seen: a cell the wrong way round on a board that is still charged. Read every finding, whoever it is from. | test:test_the_battery_mosfet_survives_the_pulse_and_the_kick |
| 79 | "Stronger" MOSFETs made it worse: less resistance, more current. Simulate the corner before choosing the cure. | test:test_the_battery_mosfet_survives_the_pulse_and_the_kick |
| 80 | A gate that is held by 1 megohm belongs to whatever leaks. Multiply every large resistor by the leakage of what hangs on it. | test:test_leakage_must_not_open_it |
| 81 | The router said "0 open" and KiCad found a supply in three pieces: vias of other nets had cut its area. Compute the copper as it will be poured, with every clearance. | test:test_a_supply_area_stays_in_one_piece |
| 82 | 164 checks passed and "VBAT" was printed beside the ground point. Look at the picture, every time, and then write the check. | test:test_a_test_point_is_not_read_as_its_neighbour |
| 83 | The reversed cell of the robot board was a question to every board with such an input. Three finished ones, reviewed twice, had the same gap for up to 8 seconds. A finding belongs to the circuit, not to the board. | test:test_a_supply_input_is_empty_before_anybody_can_turn_it_round |
| 84 | Two new resistors threw a proven placement of 162 parts away. A small change keeps what works and finds room for what is new. | test:test_a_small_change_keeps_the_placement |
| 85 | A card said 11 A2s for a fuse that melts at 5.6. A simulator is as good as the figures that somebody typed: a reviewer compares them too. | test:test_the_cards_of_the_fuses_say_what_the_sheet_says |
| 86 | "Passed once" was taken for "proven", and the block was never looked at again. Three serious faults sat in such blocks. A new board gets one look at everything; its past is information for the reviewer, not an exemption. | test:test_a_new_board_of_old_blocks_is_looked_at_as_a_whole |
| 87 | A supply input passed at 0.3 A and was used at 0.5 A as proven. The same parts under more load are a new question. | test:test_the_same_block_under_more_load_is_a_new_question |
| 88 | An inherited fault lost its place on the way and never reached the third board with the same input. | test:test_an_inherited_fault_travels_on_and_does_not_come_home |
| 89 | 0.13 mA came from a curve headed "typical". The table on the page before allows 3.3 times as much, and a hot board would not have been seen by the USB port. A limit is checked against what the maker guarantees. | test:test_an_open_usb_port_is_empty_with_the_worst_diode |
| 90 | Nine wrong boards passed every check: a pump without a flyback diode, one that ran in reset, a transistor that never switched on. The bench had only asked how a board fails, and never whether it does its job. | test:test_no_mistake_passes |
| 91 | The assumed motor was changed until it fitted the driver. What is assumed is written down with its source, and what has no margin is asked before the order. | test:test_what_is_assumed_and_has_no_margin_reaches_the_order_sheet |
| 92 | Reviewers asked the user the same question at every check, and it reached nobody. A question goes on the page that is read before the money is spent. | test:test_the_order_sheet_says_what_was_assumed_and_asked |
| 93 | The rules lived in the blocks, so a circuit that was no block had none. A principle is tested on the nets. | test:test_no_mistake_passes |
| 94 | The cards held a limit that stands in no datasheet (5.5 V, where the maker says 3.63), a resistance guessed between two rows, and the clamp voltage of another maker's part. A machine compares every figure with its page in seconds, and with the column it stands in. | test:test_a_typical_value_is_no_limit |
| 95 | The planted faults were wrong parts and wrong values, never a missing one. What is not measured is not known: now some are left out. | test:test_a_missing_part_can_be_planted |
| 96 | A footprint forbade tracks on one side, and the tool forbade them everywhere and then crashed. It said "4 connections open" and not which. A failure names its cause. | test:test_a_keep_out_close_round_the_pads |
| 97 | The wires of a pump that touch destroy its transistor before the fuse melts, and it stays on for good. Every output is asked now, not only motor bridges. | test:test_no_mistake_passes |
| 98 | A plug says nothing about the voltage behind it: 5, 9, 12, 19 and 24 V come with the same round one. The bench tries them. | test:test_no_mistake_passes |
| 99 | The start current of a pump is also what it draws while it is jammed, and then for hours. Size switches and tracks for that. | test:test_no_mistake_passes |
| 100 | A supply input took 24 V for a fault of the user. Three finished boards burned their surge clamp with it, and no fuse melted. A question about one new board closed the gap on all of them. | test:test_nothing_passes_the_cut_off_in_the_first_moment |
| 101 | A hand calculation gave 4.8 of 5 V and was wrong: it had forgotten a path. The card did not know the limit, so the bench did not look. Every limit of a new part goes on its card, and a value close to its limit is a reason to change the circuit. | test:test_no_mistake_passes |
| 102 | A supply that leaves the board unlimited: a short outside pulls the source down, and the transistors of the input lose their gates and burn. A fuse waits for more than the source can give. | test:test_mistakes_with_a_protected_switch |
| 103 | Each motor was tested alone. A robot that drives off starts both. Loads behind one limit are added up. | test:test_two_motors_start_together |
| 104 | A question went to three boards because they have the same screw terminal. Connectors and fuses say nothing, and where a rule of the bench asks the same, the machine answers and no agent has to. | test:test_a_rule_of_the_bench_answers_for_the_other_boards |
| 105 | The package left out half of the tool's data. It worked for everybody who had the repository and for nobody who had installed it. | test:test_everything_the_tool_reads_is_in_the_package |
| 106 | The bench had tried a motor lead on ground and on its neighbour, and not on the plus of the battery. A shunt in the supply never sees that current. Every place of a protection has a path round it: draw the path first. | test:test_a_motor_lead_on_the_plus_of_the_battery |
| 107 | Boards changed by hand passed the check while `fab/` still held the old Gerbers. An order folder must know which copper it was made from. | test:test_gerbers_of_an_older_board_say_so |
| 108 | A tool that decides cannot say why, and a designer who may not decide stops thinking about the layout. The designer draws, the tool measures. | test:test_a_complete_drawing_has_no_faults |
| 109 | A helper put supply vias where that supply had no copper on the inner layer. Whoever does the dull work has to ask the same questions as the designer. | test:test_a_via_lands_on_copper_of_its_own_supply |
| 110 | The metal case of a crystal is a shell like that of a plug: only ground may pass under it. | test:test_a_wire_under_a_metal_case_is_found |
| 111 | Filled vias made a four-layer board dearer than one with six. Ask for both prices. | test:test_both_outer_layers_run_over_ground_at_the_same_distance_as_on_four |
| 112 | A drawn layout passed every check, and its author was the only one who had looked at it. Copper that a designer drew needs a new reader, like a circuit. | test:test_copper_that_was_drawn_by_hand_needs_a_second_pair_of_eyes |
| 113 | Areas of copper had no temperature check, because only tracks were looked at. Twelve checks were missing and the board was green. Compare which questions were asked, not only the answers. | test:test_a_narrow_neck_of_an_area_gets_warm_like_a_track |
| 114 | Every check passed on a board whose LED was turned round. Mistakes were then made on purpose in finished circuits, 445 of them, and 306 went unnoticed. Break the circuit yourself, and look at what nobody objects to. | test:test_what_nobody_would_notice_is_listed |
| 115 | The rules lived in the blocks and the cards, so a circuit that the designer invented had few. That made the library the safe choice, and not the best one. Decoupling, pull-ups, crystals, LEDs and the names of pins are asked of every circuit now. | test:test_mistakes_in_a_circuit_without_a_block |
| 116 | An electrolytic capacitor could be turned round on every board: its rating stood in the list of parts and never reached the part, and without a rating nobody asked. | test:test_an_electrolytic_capacitor_turned_round |
| 117 | "seen = memory" marked figures that nobody had confirmed, and nothing read the mark. One of the four was wrong. A warning that no machine reads is a comment. | test:test_a_card_from_memory_is_no_card |
| 118 | The same 5 V sensor was stopped behind a JST plug and passed behind a pin header: the bench knew the connectors by name. Say what is not meant, and test the rest. | test:test_a_pin_header_is_wired_by_hand_too |
| 119 | The shop's link for one processor leads to the datasheet of its relative. Ask the PDF for the name of the part before you believe a table in it. | test:test_the_sheet_of_a_relative_is_noticed |
| 120 | A machine reads the limits of a new chip out of the PDF in seconds, and now and then takes a condition for a limit. What it types is a draft, and stops the board until somebody has compared it. | test:test_the_draft_has_to_be_read_by_somebody |
| 121 | The bench said "All met" for a board that the arithmetic had already found too hot. One command answers for everything that can be known at that moment. | test:test_the_bench_does_not_say_all_met_while_the_board_is_too_hot |
| 122 | Capacitors at the other end of the board counted as the input capacitor of a converter. A capacitor serves the chip that it stands beside. | test:test_mistakes_in_a_circuit_without_a_block |
| 123 | With both supplies on, nobody saw that a diode was missing and that the board stayed dark on one of them. Try each supply alone. | test:test_a_board_that_is_dark_on_one_supply_alone |
| 124 | Large boards were left to the automatic layout because an empty page takes hours, and what it made could not be edited. Write its placement down as a drawing, and improve that. | test:test_a_sketch_is_a_whole_board |
| 125 | A board had 119 passed checks and no failure, and a wire for 4 A ran through a neck that gets 146 K warmer than the board. Nobody had said who draws the current, so the check had skipped the wire without a word. What cannot be measured has to be assumed at its worst, or be named. | test:test_a_wire_whose_load_nobody_states_is_measured |
| 126 | Every ground was called GND, so an isolated input was joined to the rest in the simulator, by the ground plane and by a mounting hole. An isolated part of a board needs a ground, a place and a gap of its own, measured on the finished copper. | test:test_a_wire_across_the_gap_is_no_isolation |
| 127 | With the gate wires of two phases exchanged the motor would still turn, and what keeps the two transistors of a phase apart would be gone. Both transistors of a half bridge hang on the same half of their driver. | test:test_mistakes_in_the_power_stage |
| 128 | A sensor that looks at the floor had to stand on the top side, because the tool knew one side only. JLCPCB turns the parts of the bottom by its own rule: look it up, and replay it. | test:test_the_placement_file_turns_what_is_below |
| 129 | What a person moved or drew in KiCad was lost at the next build, except for the places of the parts. So nobody drew in KiCad. Read the copper back, write down only the differences, and compare once more. | test:test_what_was_changed_in_kicad_comes_back |
| 130 | A library table was missing in the project, and the search tried a dozen placements against it, for nine minutes. A fault that is word for word the same on three routed boards does not come from the placement. | test:test_a_fault_that_no_placement_cures_stops_the_search |
| 131 | At 25 V the charging of the bulk capacitor ages a 1 A fuse with every plug. The fuse is chosen by its melting figure, too, and not only by the current. | test:test_the_fuse_survives_its_own_capacitor |
| 132 | The name of a part does not always tell its value: 2R010 is 2 W and 10 mohm. Where a name can be read in two ways, ask the listing instead of guessing. | test:test_where_the_name_says_nothing_the_listing_does |
| 133 | The draft for a P-channel transistor called it an N-channel one, because the symbol was a plain one. The listing knew better. A guess uses everything that was read. | test:test_a_p_channel_transistor_is_not_taken_for_its_opposite |
| 134 | Fourteen commands and a page of method: after a break nobody knew what came next. `boardc next` looks at the files and names the first thing that is not finished. | test:test_every_stage_names_the_next_step |
| 135 | On a motor stage that met every demand, 58 of 90 mistakes went unnoticed: a bridge without its capacitor, a gate ten times too slow, a shunt with a tenth of its value. Whatever the list shows on one board becomes a rule for every circuit of that kind, not a test for that board. | test:test_mistakes_in_the_power_stage |
