"""The layout of the three-phase driver. The current comes in on the left and leaves on the right: supply, processor, gate driver, transistors, motor."""


def draw(p):
    p.plane("VM")

    p.step("Power entry", "Terminal, fuse, transistor and clamp in the order of the current. The bulk capacitor is the last")
    p.place(J201=(4.6, 27, 270), F201=(7.7, 20.1, 90), Q201=(14.4, 17.4, 180), D201=(20.6, 10, 90), R201=(22.5, 19.8, 180), D202=(23.9, 16.5))
    p.place(C201=(18.3, 28.5, 270), R202=(27, 47, 90), R203=(31, 47, 90))

    p.step("12 V converter", "Beside the gate driver, which is all that it feeds")
    p.place(U301=(50.8, 9.5, 180), L301=(46.6, 15.6, 270), C301=(57.4, 7.1), C302=(58.9, 9.7), C303=(55.6, 10.3, 270), C304=(45.7, 10.9, 270))
    p.place(C305=(45.3, 20.4, 270), C306=(48.1, 19.7), R301=(45.2, 7.5), R302=(46.4, 5.6, 180), R303=(54, 4.6, 90))

    p.step("3.3 V converter", "On the way from the entry to the processor, away from the motor")
    p.place(U401=(13.2878, 57.8243, 270), L401=(19.3, 60.3), C401=(15.1121, 52.5365), C402=(13.8121, 48.9365, 90), C403=(11.5, 52.3, 90), C404=(14.6, 63))
    p.place(C405=(23.6, 63.9, 270), C406=(24.7, 59.9), C407=(25.2, 57.4), R401=(7, 60.2), R402=(9.4, 61.2, 270), R403=(8.6, 55, 180))

    p.step("Processor", "Turned so that the timer outputs look at the gate driver. The crystal is on the quiet side")
    p.place(U501=(40, 30), C501=(43.3, 37.6, 270), C502=(46.3, 25), C503=(36.8, 22.5, 90), C504=(34.6, 24.2, 90), C505=(45.3, 37.2, 270))
    p.place(FB501=(37, 37.9), C506=(41.7, 37.7, 270), C507=(40, 37.6, 270), C508=(45.6, 34.4))
    p.place(Y701=(31.5, 26.5, 180), C701=(31.7, 23.7, 180), C702=(32.2, 30, 270), C601=(29.5, 30, 90), R601=(28, 21.3, 180), SW601=(28, 37))
    p.place(J801=(27, 8, 90), D1501=(31, 13), R1501=(34.5, 13))

    p.pins("U501", CAN_TX="PA12", CAN_RX="PA11", LED_RUN="PB5")

    p.step("CAN", "At the edge below the processor, clamp first")
    p.place(U901=(53.4, 51.6, 270), C901=(53.3, 46.1, 90), R901=(55.9, 45.1, 270), J901=(54, 65.4), D901=(51.3, 57.6, 90), R902=(45.5, 57.9, 180))
    p.place(R903=(46.6, 53.6, 180), R904=(34, 62, 270), R905=(38.6, 59.8, 270), JP901=(44.8, 67.6, 90))

    p.step("Gate driver", "In the middle of its three phases, whose order follows its pins: A above, C below. Each bootstrap capacitor at its two pins, turned so that the wire of the gate passes between its pads")
    p.place(U1001=(54, 31), C1001=(50.2, 32.8, 270), C1002=(56.6, 26.2), C1003=(58.8, 30.75, 270), C1004=(57.6, 35.2, 180))

    p.step("Phases", "The lower transistor above the upper one, both turned by 270 degrees: the gates look at the driver, and drain and source meet in one area that runs straight to the terminal")
    rows = {"A": (11, 1100), "B": (28, 1200), "C": (45, 1300)}
    for x, (y, n) in rows.items():
        p.place(**{f"Q{n + 1}": (68, y + 8, 270), f"Q{n + 2}": (68, y, 270), f"R{n + 1}": (63.2, y + 5.1), f"R{n + 2}": (63.2, y - 2.9), f"R{n + 3}": (63.4, y + 3.4, 180), f"R{n + 4}": (64.6, y - 4.6),
                   f"C{n + 1}": (73.4, y + 9)})
    p.on_edge(J1401=36.4)
    p.place(R1401=(77.5, 8.1), R1402=(32.1, 34.1), C1401=(31.6, 32.4, 180))
    p.place(TP1601=(28, 42), TP1602=(2.8, 42.1), TP1603=(41, 15), TP1604=(28.2, 53.3))

    p.step("Phase areas", "4 A, and the shortest loop between capacitor and transistors")
    way = {"A": [(72.5, 10), (72.5, 11), (88.3, 11), (88.3, 28.4), (82.6, 28.4), (82.6, 16.7)], "B": [(81.8, 27), (81.8, 29.2), (88.3, 29.2), (88.3, 33.7)],
           "C": [(82.6, 44), (82.6, 34.4), (88.3, 34.4), (88.3, 50.7)]}
    for x, (y, _) in rows.items():                           # the corner at the bottom left stays free: there is the gate
        p.area(f"PH_{x}", "F.Cu", (65.6, y - 1), *way[x], (66.9, y + 5.7), (66.9, y + 4.3), (65.6, y + 4.3))
    for y, _ in rows.values():
        p.area("VM", "F.Cu", (64.6, y + 6.9), (72.9, y + 11.5), name=f"VM {y}")
        p.via("VM", *[(65.1, y + 8 + 0.9 * i) for i in range(4)], *[(70.95, y + 7.4 + 0.9 * i) for i in range(2)], *[(70.95, y + 10.1 + 0.9 * i) for i in range(2)])

    p.step("Current through the shunt", "One strip on the bottom collects the three lower transistors. It lies over the ground layer, so the loop stays flat")
    for y, _ in rows.values():
        p.area("SHUNT", "F.Cu", (64.8, y - 5.6), (71.2, y - 5.6), (71.2, y - 2.4), (66.9, y - 2.4), (66.9, y - 3.8), (64.8, y - 3.8), name=f"SHUNT {y}")
        p.via("SHUNT", *[(66.9 + 0.9 * i, y - 4.2) for i in range(5)], *[(66.9 + 0.9 * i, y - 5.1) for i in range(5)])
    p.area("SHUNT", "F.Cu", (70, 5.4), (75.2, 9.9), name="SHUNT to the resistor")
    p.area("SHUNT", "B.Cu", (66.3, 5.3), (71.1, 41.4), name="SHUNT strip")
    p.area("GND", "F.Cu", (79.6, 5.9), (82.9, 10.6), name="GND of the shunt")
    p.via("GND", *[(82.2, 6.4 + 0.9 * i) for i in range(5)], *[(80.4 + 0.9 * i, 10.3) for i in range(2)])

    p.step("Cooling", "The vias under a chip are where its pad is, so everything else goes round them")
    p.cool("U301"), p.cool("U401"), p.cool("U1001")

    p.step("Planes", "A via beside every pad that belongs to a plane")
    p.taps("GND", "VM")

    p.step("Gates", "Before everything else that the router finds")
    p.route(*[f"{n}_{x}" for x in "ABC" for n in ("GHR", "GLR", "BST", "GH", "PH", "GL")], "SHUNT")
    p.step("Slow wires", "Nothing here is fast or carries current, so the router may find the way")
    p.route(*[n for n in p.b.nets if p.b.on(n) and len(p.b.on(n)) > 1 and p.b.nets[n].kind != "ground" and n not in ("VM", "SHUNT") and not any(t.net == n for t in p.tracks) and n[:2] not in ("PH",)])
    p.stitch()
