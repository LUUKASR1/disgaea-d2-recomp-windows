"""First script the packaged launcher runs: _internal/start.py (see windows/host/host.c)."""
import os
import runpy
import sys

here = os.path.dirname(os.path.abspath(__file__))
# The launcher and its scripts ask these two whether they run packaged and where the package is.
sys.frozen = True
sys._MEIPASS = here
sys.dont_write_bytecode = True
os.environ['TCL_LIBRARY'] = os.path.join(here, 'tcl', 'tcl8.6')
os.environ['TK_LIBRARY'] = os.path.join(here, 'tcl', 'tk8.6')
sys.argv[0] = sys.executable
runpy.run_path(os.path.join(here, 'windows', 'launcher.py'), run_name='__main__')
