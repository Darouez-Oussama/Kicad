# Drawing a board

`layout.py` beside `board.py` holds the layout as the designer drew it. Every build draws it again, so no decision gets lost, and nothing is searched or moved.

```python
def draw(p):
    p.plane("+3V3")

    p.step("Place", "USB on the left, because the PC is there")
    p.on_edge(J1=17)
    p.place(U1=(30, 19, 90), C1=(27.4, 24.6, 270))
    p.pins("U1", CAN_TX="GPIO11", CAN_RX="GPIO10")

    p.step("USB", "one line from the plug to the chip, no via")
    p.pair("USB_DP", "USB_DM", ("U2.4", "U2.6"), ("U1.USB_DP", "U1.USB_DM"), (14.7, 17), (24.9, 17))
    p.track("CC1", "J1.A5", (8.5, 15.75), "R1.1")

    p.step("Ground", "a via beside every pad, the rest fills a grid")
    p.taps("GND", "+3V3")
    p.stitch()
```

**Do not start from an empty page.** `boardc sketch DIR` lets the placer make the first drawing and writes it down as `layout.py`: every part with its place, sorted by block, and the wires left to the
router. The board is whole from the first minute, and stays whole while you take over one group after the other: move its parts, replace its nets in `p.route()` by copper of your own, and write down why. A
step that still says "found by the placer" has no reason yet. On the largest example, 184 parts, a sketch takes two minutes and leaves four places to cure. On boards of up to 92 parts it left none or one.

Two whole boards: [rp2040-can](../examples/rp2040-can/layout.py) with 53 parts, and [diffdrive-eth](../examples/diffdrive-eth/layout.py) with 184.

## Places

Millimetres from the top left corner, y down, seen from the top. Turns are counter-clockwise, as in KiCad.

| | |
|---|---|
| `p.step(title, why)` | what follows belongs together. Titles and reasons are printed in the report |
| `p.place(U1=(x, y, turn), ...)` | all parts come before the first track |
| `p.on_edge(J1=25)` | a connector, 25 mm along the edge that `board.py` gives it, turned and pushed out as it asks |
| `p.beside("C1", 1, "U1.8", 0, 1.4, 270)` | a part so that its pin 1 stands 1.4 mm below pin 8 of U1 |
| `p.pins("U1", LED="PB3", CAN_TX=14)` | pins that `board.py` left open. An illegal one is refused, with the legal ones |
| `p.plane("+3V3")`, `p.plane("VMOT", (0, 0), (40, 30))` | the inner supply layer, whole or in part. The area drawn last wins |

## Copper

| | |
|---|---|
| `p.track(net, a, b, c, ...)` | a wire through these points |
| `p.pair(plus, minus, start, end, middle line ...)` | two wires with the width and gap of their impedance |
| `p.lines([(net, a, z), ...], middle line ..., pitch=)` | several wires side by side |
| `p.via(net, (x, y), ...)`, `p.tap(net, "C1.2", dx, dy)` | a via, or a pad with its via beside it |
| `p.area(net, "F.Cu", corners ...)` | a piece of copper |
| `p.cool("U1")`, `p.taps(nets ...)`, `p.stitch()` | vias under a chip, beside every pad, and on a grid |
| `p.route(nets ...)` | whole nets that the router finds round everything drawn so far. It moves none of it |

A point is `(x, y)`, `(x, None)` for "same y as before", a pad `"U1.8"`, `"U1.PA0"` or `"U1.USB_DP"`, or a spot beside one: `("U1.8", 0.5, 0)`. `"J1.2#1"` is the second pad with that number.
Between two points the wire runs straight and ends in a diagonal. `"/"` before a point puts the diagonal first, `"-"` draws one direct line. `"B.Cu"` between two points goes on along the bottom, with a via if there is
no pin to use.

The width comes from the current or the impedance of the net, and a pad that is narrower gets a neck. `w=` says otherwise.

## Drawing in KiCad

Some things are quicker with a mouse. Open `kicad/<name>.kicad_pcb`, move, draw, delete, save, and run `boardc adopt DIR`. It compares the board with the drawing and writes the differences to the end of
`layout.py`: a part that moved gets its new place, a changed net loses the old wires with `p.erase()` and gets the new ones, and an area that you added becomes a `p.area()`. Then it draws the result and
compares again. Write down why, as for any other step. Without a `layout.py`, `boardc adopt DIR --copper` turns the whole board, as it is, into one.

What belongs in `board.py` stays there: a part on the other side, a new part or a new net is named, and not taken over.

## The answer

`boardc draw DIR` takes a few seconds. It names what touches, what comes too close, what ends in nothing, what is not joined, which part stands too far from its pin and which wire is too long, each with its place, and it draws a picture with
these spots marked. `--box 40,30,60,50` shows a corner of the board. It is exact for tracks, vias and pads. KiCad judges the rest in `boardc build`, and has the last word.

When little is left to cure, it names the weakest spots, worst first: a wire that goes twice as far as it needs to, a fast one that dives, a supply that loses too much in a track, a capacitor that stands far
away. None of them is a fault. They are what a designer sees in a picture and does not see in coordinates.

## Six layers

`stackup="JLC06161H-7628"`: signals, ground, signals, supplies, ground, signals. The outer layers lie over ground at the same distance as on four layers, so a drawing fits both. `"In2.Cu"` is a third layer for tracks, only for `track`,
because the router knows the outer two. Vias may stand in any pad there, since JLCPCB fills them at no extra cost.

`boardc quote DIR` makes the same drawing on the other number of layers in `quote/`, judged and complete, so that you can ask for two prices.

## What it was worth, on two boards

| | rp2040-can, by the tool | drawn | diffdrive-eth, by the tool | drawn |
|---|---|---|---|---|
| Vias in signal wires | 8 | 0 | 83 | 61 |
| Signal wire | 217 mm | 280 mm | 1320 mm | 1606 mm |
| Lost in the worst motor path at 1 A | | | 48 mV | 3 mV |
| Checks passed | all | all | all | all |

The drawn boards are cleaner and can say why a part stands where it does. The automatic ones pack parts closer and use less wire. In the drawing of the large board the router found 25 slow nets of 110.

A new agent then looked at each drawn board. Both found the fault that was planted, and neither found a fault in the copper. One asked whether the bootloader of the motor board can choose the wrong port, and a judge settled that with ST's
own document. Drawing with areas also showed a hole in the judge: only tracks were checked for heat. That was closed, and it now applies to every board. Neither board has been built.
