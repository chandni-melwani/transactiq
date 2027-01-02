"""Makes UPI-style simulated data. It is never real UPI data."""

from transactiq.simulator.config import SimConfig
from transactiq.simulator.generate import Simulation, simulate

__all__ = ["SimConfig", "Simulation", "simulate"]
