"""Old name of form_prep.py (it now plans Greenhouse and Ashby forms). Same arguments."""
import os
import runpy
import sys

sys.argv[0] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "form_prep.py")
runpy.run_path(sys.argv[0], run_name="__main__")
