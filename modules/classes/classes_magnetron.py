from .classes_base import HTProcess
from .functions_shared import *

MAGNETRON_WRITER_VERSION = 0.99

class MagnetronProcess(HTProcess):
    def __init__(self,
                 file_path: str | Path | list[str | Path]
                 ) -> None:
        super().__init__(file_path)

        self.unit_map = {
            "time": mu.s,
            "MP11 pressure": mu.mbar,
            "M11 pressure": mu.mbar,
            "M21 pressure": mu.mbar,
            "RF1 sputtering power": mu.W,
            "RF1 reflected power": mu.W,
            "RF1 voltage": mu.V,
            "accord": mu.percent,
            "charge": mu.percent,
            "DC1 current": mu.A,
            "DC1 power": mu.W,
            "DC1 voltage": mu.V,
            "DC2 current": mu.A,
            "DC2 power": mu.W,
            "DC2 voltage": mu.V,
            "Substrate holder temperature": mu.Celsius,
            "DG11 gaz flow": mu.cm**3 / mu.min,
            "DG12 gaz flow": mu.cm**3 / mu.min,
            "DG13 gaz flow": mu.cm**3 / mu.min,
        }

