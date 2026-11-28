"""privacy-rights-ops-lab: individual-rights request operations, audited as a workflow.

Educational lab based on 'AI Governance, Privacy, and U.S. Data Protection' (G. Phnoni),
Ch. 34-35 and Appendix H.  Synthetic data only.  Not legal advice.
"""

from .common import DISCLAIMER, LabError, load_scenario
from .engine import run_scenario

__all__ = ["DISCLAIMER", "LabError", "load_scenario", "run_scenario"]
__version__ = "0.1.0"
