"""Differential-drive controller: two DC motors through an L298N, two quadrature encoders, Ethernet and USB.

The situation, in the words it was asked in: "a card for differential drive control: 2 quadrature encoder inputs on timers
in encoder mode, a timer for controlling the L298N, with ethernet and usb on the board"."""
from boardc import Board
from boardc.blocks import Schmitt, buck, diode_or, encoder, entry, ethernet, l298, led, stm32, test_points, usb_c

MOTOR_A = 1.0            # worst continuous current of one motor, A. The L298N heat below follows from this number.

b = Board("diffdrive-eth", size=(100, 90), stackup="JLC04161H-7628", title="Differential drive controller", ambient=(0, 40), board_rise=20)

# power: 3S lithium pack, 9.0 V empty to 12.6 V full
vm = entry(b, "VMOT", v=(9.0, 12.6), amps=2.8, edge="W", slide=(8, 36))
v5 = buck(b, vm, "+5V", amps=0.3)                                   # encoders and L298 logic
b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.5, drop=0.1)
vsys = diode_or(b, "VSYS", [vm, "VBUS"], amps=0.45)                 # logic runs from the battery or from USB alone
v33 = buck(b, vsys, "+3V3", amps=0.45, key="AP63203WU-7")           # an LDO would sit at 143 C here

# brain
mcu = stm32(b, "STM32F407VGT6", v33, vcap=("VCAP_1", "VCAP_2"))
usb_c(b, "USB_DP", "USB_DM", edge="E", slide=(8, 66), sense=mcu, bulk="470n")        # 10 uF follow behind the diode, and a port charges 10 at most
mcu.fix({"USB_OTG_FS_DP": "USB_DP", "USB_OTG_FS_DM": "USB_DM"})
ethernet(b, mcu, v33, edge="E", slide=(20, 82))

# motion
l298(b, mcu, vm, v5, MOTOR_A, edge="N", slide=(10, 84))
buffers = Schmitt(b, v33)
for side, slide in (("LEFT", (8, 44)), ("RIGHT", (54, 90))):         # each encoder on the side of its motor
    encoder(b, mcu, buffers, side, v5, edge="S", slide=slide)
b.note("Keep the wheels still while you program over USB. The ROM bootloader also listens on PB5, PB6 and PB7, where the encoders arrive, and wants a steady level there (AN2606 p. 50, 171).")

# people
b.group("Status LEDs", "MCU")
led(b, "+3V3", "+3V3", "green", name="PWR")
led(b, "LED_RUN", "+3V3", "green", name="RUN")
led(b, "LED_FAULT", "+3V3", "red", name="FAULT")
mcu.io("LED_RUN", "LED_FAULT")

test_points(b, "GND", vm, v5, vsys, v33)
