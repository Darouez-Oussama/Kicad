# Review checklist

Only things that `pcbgate` and KiCad do **not** prove. For each line write the evidence, or "not checked".

## Power
- [ ] Input survives reverse polarity, hot plugging and the highest voltage the source can give
- [ ] Capacitor voltage ratings, and ceramic capacitance left at the working voltage
- [ ] Regulator: minimum load, dropout, stability with these output capacitors, inductor saturation current
- [ ] Heat: (Vin − Vout) × I for each linear regulator, against its thermal resistance on *this* copper
- [ ] Trace width and via count for each current; power-up order if a datasheet asks for one
- [ ] No current path into an unpowered chip through its I/O pins

## Chips
- [ ] Every enable, reset, boot and address pin has a defined level at power-up, before firmware runs
- [ ] MCU: chosen pins can do the chosen function, all at the same time, and are 5 V tolerant where needed
- [ ] MCU: pins that move or glitch during reset do not drive a motor, relay or heater
- [ ] Logic levels match in both directions; open-drain outputs have pull-ups
- [ ] Crystal load capacitors calculated, crystal close to its pins
- [ ] Exposed pad connected as its datasheet says, with vias
- [ ] Every part of the maker's reference circuit is there, or its absence has a reason

## Outside world
- [ ] Each connector: pin 1, mating side, cable order, and gender, against the real part
- [ ] TX goes to RX; the label on the silkscreen says whose TX it is
- [ ] ESD protection on every line a person can touch, placed at the connector
- [ ] Relay, motor and solenoid loads have a path for their turn-off current
- [ ] Each load works at the lowest supply, and its start melts no fuse and trips no limit
- [ ] A supply plug or its bare wires cannot go into another connector, or do no harm there

## Layout
- [ ] Switching regulator matches its datasheet layout figure
- [ ] Unbroken ground under fast and sensitive signals; a ground via beside each layer change
- [ ] Antenna keep-out on all layers, at the board edge
- [ ] Mounting holes: screw head clearance, connected or isolated on purpose
- [ ] Room for a soldering iron, cables, a debugger and the enclosure

## Making it
- [ ] Limits in the board setup match the chosen fab's page, on the day you order
- [ ] Polarity and pin 1 visible *after* parts are fitted
- [ ] Order codes in stock with the package you drew; second source for the scarce ones
- [ ] Fiducials and rails if the assembler wants them

## If it does not work
- [ ] Test point for every rail, ground, reset and each bus
- [ ] Debug header reachable in the enclosure
- [ ] 0 Ω links or spare footprints wherever you were unsure
