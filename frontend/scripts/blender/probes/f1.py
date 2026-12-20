# Rocketdyne F-1, the Saturn V first-stage engine: built by lib/engines.py from the spec's
# "engine" block (every number sourced there).
import math
from lib import engines

def build(spec):
    with engines.parts.assembly("f1", core=True):
        hardware = engines.build(spec["engine"], "f1", lod="full")
        # Join the highlights around turned parts and stiffening bands while
        # retaining the shoulder at each machined step. Flat caps stay crisp.
        for part in hardware:
            if part.name.startswith(("f1_nozzle_hoop", "f1_extension_hoop", "f1_manifold_joints",
                                     "f1_interface_band_end", "f1_interface_panel_end",
                                     "f1_fuel_valve", "f1_oxidizer_valve", "f1_oxidizer_seat",
                                     "f1_fuel_seat", "f1_dome_flange", "f1_gimbal_disc")):
                part.data.shade_smooth()
                part.data.set_sharp_from_angle(angle=math.radians(37))
