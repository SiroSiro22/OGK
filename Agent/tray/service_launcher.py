"""Protected launcher used by run-service-ui.ps1 with Python isolated mode."""
from pathlib import Path
import runpy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
runpy.run_module('ogk_agent.service_ui',run_name='__main__')
