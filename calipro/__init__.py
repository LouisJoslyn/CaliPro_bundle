"""CaliPro: a calibration protocol that uses parameter density estimation to find
the region of parameter space where a complex model fits data.

If you use CaliPro, please cite:
    Joslyn LR, Kirschner DE, Linderman JJ. CaliPro: A Calibration Protocol That
    Utilizes Parameter Density Estimation to Explore Parameter Space and Calibrate
    Complex Biological Models. Cell Mol Bioeng. 2021;14(1):31-47.
    doi:10.1007/s12195-020-00650-z. PMCID: PMC7878626. PMID: 33643465.
"""
__version__ = "0.2.0"

from .citation import BIBTEX, CITATION_TEXT  # noqa: E402,F401
from .config import Config, ConfigError, load  # noqa: E402,F401
