# The vacuum variant uses the SN1 upper assembly as an explicit estimate.
from lib import includes, parts
from probes.raptor3 import detailed_engine


def build(spec):
    with parts.assembly("raptor3vac", core=True):
        detailed_engine(spec["engine"], includes.spec(spec, "raptor3"), "raptor3vac")
