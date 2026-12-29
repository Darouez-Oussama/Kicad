"""What JLCPCB can make. Stackups, limits and the CPL/BOM writer live here so that one file is checked against their page.

The figures were read from jlcpcb.com/capabilities/pcb-capabilities and jlcpcb.com/impedance on 2026-12-26. They change, so
ORDER.md prints them for you to compare with the page on the day you order."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Copper:
    name: str
    um: float
    below_mm: float = 0.0        # dielectric to the next copper layer
    er: float = 0.0
    material: str = ""


@dataclass(frozen=True)
class Stackup:
    name: str
    copper: tuple
    plane: dict                  # inner layer -> "GND" or "power"
    limits: dict
    mask_mm: float = 0.015
    mask_er: float = 3.8
    filled: bool = False         # vias are filled and capped at no extra cost, so they may stand in any pad
    twin: str = ""               # the same outer layers on another number of layers: a second quote
    oz: int = 1                  # outer copper. Above 1 the prepreg is JLCPCB's choice, so no impedance is promised

    @property
    def layers(self):
        return tuple(c.name for c in self.copper)

    @property
    def thickness(self):
        return sum(c.um / 1000 + c.below_mm for c in self.copper)

    @property
    def power(self):
        """The inner layer that the supplies share, or None."""
        return next((l for l, role in self.plane.items() if role == "power"), None)

    @property
    def signal(self):
        """Layers for tracks: the outer two, and an inner one that is no plane."""
        return tuple(l for l in self.layers if l not in self.plane)

    def beside(self, layer):
        """The plane that a track on this layer runs over: ground if one is next to it."""
        i = self.layers.index(layer)
        near = [self.layers[k] for k in (i - 1, i + 1) if 0 <= k < len(self.layers)]
        return next((l for l in near if self.plane.get(l) == "GND"), near[0] if i else near[-1])

    def reference(self, layer):
        """(distance in mm, er) from an outer layer to the plane it runs over."""
        i = self.layers.index(layer)
        c = self.copper[i] if i == 0 else self.copper[i - 1]
        return c.below_mm, c.er


# What we allow ourselves. Looser than JLCPCB's minimum wherever that costs nothing.
LIMITS_4 = dict(track=0.127, clearance=0.127, drill=0.30, via=0.50, ring=0.10, edge=0.30, hole_hole=0.25, hole_copper=0.20, fab_drill=0.20,
                jlc="track/space 0.09 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. "
                    "Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.5 mm. Text 1.0 mm high, lines 0.15 mm")
LIMITS_2 = dict(track=0.127, clearance=0.127, drill=0.30, via=0.60, ring=0.15, edge=0.30, hole_hole=0.25, hole_copper=0.20, fab_drill=0.20,
                jlc="track/space 0.10 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. "
                    "Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.6 mm. Text 1.0 mm high, lines 0.15 mm")

# Thick copper is etched wider, and thin gaps close: 0.16 mm on two layers, 0.15 on more, 0.254 mm of ring round the holes of parts, 0.2 mm between pads.
THICK = dict(track=0.18, clearance=0.16, drill=0.30, via=0.60, ring=0.15, edge=0.30, hole_hole=0.25, hole_copper=0.20, fab_drill=0.20, pad_ring=0.254,
             jlc="2 oz outer copper: track/space 0.16 mm on two layers and 0.15 on more (we use 0.18 / 0.16), 0.254 mm of ring round every hole of a part, 0.2 mm between pads. Read on 2026-12-29")

STACKUPS = {
    "JLC2-1.6-2oz": Stackup("JLC2-1.6-2oz", (Copper("F.Cu", 70, 1.5, 4.5, "FR-4 core"), Copper("B.Cu", 70)), {}, THICK, oz=2),
    "JLC4-1.6-2oz": Stackup("JLC4-1.6-2oz", (Copper("F.Cu", 70, 0.2104, 4.4, "7628 prepreg"), Copper("In1.Cu", 15.2, 1.065, 4.6, "core"), Copper("In2.Cu", 15.2, 0.2104, 4.4, "7628 prepreg"), Copper("B.Cu", 70)),
                            {"In1.Cu": "GND", "In2.Cu": "power"}, THICK, oz=2),
    "JLC04161H-7628": Stackup("JLC04161H-7628", (
        Copper("F.Cu", 35, 0.2104, 4.4, "7628 prepreg"), Copper("In1.Cu", 15.2, 1.065, 4.6, "core"),
        Copper("In2.Cu", 15.2, 0.2104, 4.4, "7628 prepreg"), Copper("B.Cu", 35)),
        {"In1.Cu": "GND", "In2.Cu": "power"}, LIMITS_4, twin="JLC06161H-7628"),
    "JLC04161H-3313": Stackup("JLC04161H-3313", (
        Copper("F.Cu", 35, 0.0994, 4.1, "3313 prepreg"), Copper("In1.Cu", 15.2, 1.265, 4.6, "core"),
        Copper("In2.Cu", 15.2, 0.0994, 4.1, "3313 prepreg"), Copper("B.Cu", 35)),
        {"In1.Cu": "GND", "In2.Cu": "power"}, LIMITS_4, twin="JLC06161H-3313"),
    # Six layers: signals, ground, signals, supplies, ground, signals. Both outer layers run over ground at the same distance as on four, so every width stays what it was.
    "JLC06161H-7628": Stackup("JLC06161H-7628", (
        Copper("F.Cu", 35, 0.2104, 4.4, "7628 prepreg"), Copper("In1.Cu", 15.2, 0.4, 4.6, "core"), Copper("In2.Cu", 15.2, 0.2028, 4.4, "7628 prepreg"),
        Copper("In3.Cu", 15.2, 0.4, 4.6, "core"), Copper("In4.Cu", 15.2, 0.2104, 4.4, "7628 prepreg"), Copper("B.Cu", 35)),
        {"In1.Cu": "GND", "In3.Cu": "power", "In4.Cu": "GND"}, LIMITS_4, filled=True, twin="JLC04161H-7628"),
    "JLC06161H-3313": Stackup("JLC06161H-3313", (
        Copper("F.Cu", 35, 0.0994, 4.1, "3313 prepreg"), Copper("In1.Cu", 15.2, 0.55, 4.6, "core"), Copper("In2.Cu", 15.2, 0.1088, 4.16, "2116 prepreg"),
        Copper("In3.Cu", 15.2, 0.55, 4.6, "core"), Copper("In4.Cu", 15.2, 0.0994, 4.1, "3313 prepreg"), Copper("B.Cu", 35)),
        {"In1.Cu": "GND", "In3.Cu": "power", "In4.Cu": "GND"}, LIMITS_4, filled=True, twin="JLC04161H-3313"),
    "JLC2-1.6": Stackup("JLC2-1.6", (Copper("F.Cu", 35, 1.5, 4.5, "FR-4 core"), Copper("B.Cu", 35)), {}, LIMITS_2),
}
