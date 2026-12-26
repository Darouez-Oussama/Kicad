"""Circuit blocks. Each is a function that adds parts, sizes them from the situation, and records its arithmetic."""
from .base import C, R, add, at, decouple, led, test_points  # noqa: F401
from .comms import can, ethernet, qwiic, rs485, usb_c  # noqa: F401
from .io import analog_in  # noqa: F401
from .mcu import crystal, esp32s3, rp2040, stm32, swd  # noqa: F401
from .motor import Schmitt, encoder, l298  # noqa: F401
from .power import buck, diode_or, entry, ldo  # noqa: F401
