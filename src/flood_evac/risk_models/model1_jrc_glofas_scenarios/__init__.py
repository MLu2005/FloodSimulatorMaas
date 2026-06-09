# Author: lars <lars.van.dijnen@gmail.com>
"""Model 1: JRC/GloFAS return-period road-impact data products."""

from flood_evac.risk_models.model1_jrc_glofas_scenarios.config import Model1JrcGlofasConfig
from flood_evac.risk_models.model1_jrc_glofas_scenarios.model import run_model

__all__ = ["Model1JrcGlofasConfig", "run_model"]
