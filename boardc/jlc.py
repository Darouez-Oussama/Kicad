"""What JLCPCB can make. Stackups, limits and the CPL/BOM writer live here so that one file is checked against their page.

The figures were read from JLCPCB's capability and impedance pages by people and AI sessions before December 2026.
They change. `boardc fab` therefore prints them in ORDER.md for you to compare with the page on the day you order."""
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

    @property
    def layers(self):
        return tuple(c.name for c in self.copper)

    @property
    def thickness(self):
        return sum(c.um / 1000 + c.below_mm for c in self.copper)

    def reference(self, layer):
        """(distance in mm, er) from an outer layer to the plane it runs over."""
        i = self.layers.index(layer)
        c = self.copper[i] if i == 0 else self.copper[i - 1]
        return c.below_mm, c.er


# Smallest values we use, deliberately above JLC's published minimum where that costs nothing.
# A via hole under 0.3 mm moves the order into a dearer class, so 0.3 mm is our floor on every board.
LIMITS_4 = dict(track=0.127, clearance=0.127, drill=0.30, via=0.50, ring=0.10, edge=0.30, hole_hole=0.25, hole_copper=0.20,
                jlc="4+ layers: track/space 0.09 mm, 0.3 mm via hole with 0.4/0.45 mm pad at no extra cost")
LIMITS_2 = dict(track=0.127, clearance=0.127, drill=0.30, via=0.60, ring=0.15, edge=0.30, hole_hole=0.25, hole_copper=0.20,
                jlc="2 layers: track/space 0.10 mm, 0.3 mm via hole with 0.6 mm pad")

STACKUPS = {
    "JLC04161H-7628": Stackup("JLC04161H-7628", (
        Copper("F.Cu", 35, 0.2104, 4.4, "7628 prepreg"), Copper("In1.Cu", 15.2, 1.065, 4.6, "core"),
        Copper("In2.Cu", 15.2, 0.2104, 4.4, "7628 prepreg"), Copper("B.Cu", 35)),
        {"In1.Cu": "GND", "In2.Cu": "power"}, LIMITS_4),
    "JLC04161H-3313": Stackup("JLC04161H-3313", (
        Copper("F.Cu", 35, 0.0994, 4.1, "3313 prepreg"), Copper("In1.Cu", 15.2, 1.265, 4.6, "core"),
        Copper("In2.Cu", 15.2, 0.0994, 4.1, "3313 prepreg"), Copper("B.Cu", 35)),
        {"In1.Cu": "GND", "In2.Cu": "power"}, LIMITS_4),
    "JLC2-1.6": Stackup("JLC2-1.6", (Copper("F.Cu", 35, 1.5, 4.5, "FR-4 core"), Copper("B.Cu", 35)), {}, LIMITS_2),
}
