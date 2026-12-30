import os, sys
sys.path[:0] = [os.environ["C_DIR"]]
import common
common.load_app()
import main
from pathlib import Path
main.SESSIONS_FILE = Path(os.environ["C_HIST"])
main.streamlit_app()
