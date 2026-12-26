"""boardc: a board compiler. A situation goes in, a checked KiCad project and a JLCPCB order folder come out."""
__version__ = "0.1.0"
from .model import Board, Net, Part, DesignError  # noqa: F401
