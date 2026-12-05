"""Interface Streamlit du moteur : uv run streamlit run app.py (avec l'API lancée : make run-api)."""

import importlib
import os
import sys

if os.getenv("RFP_UI_RELOAD"):
    # Développement : Streamlit relance ce script à chaque interaction mais garde les modules en
    # mémoire ; on recharge ceux de l'interface pour voir une modification sans redémarrer.
    for name in ("theme", "client", "report", "state", "views.dashboard", "views.upload", "views.analysis",
                 "views.assistant", "views.settings", "app"):
        module = sys.modules.get(f"rfp_engine.ui.{name}")
        if module is not None:
            importlib.reload(module)

from rfp_engine.ui.app import main

main()
