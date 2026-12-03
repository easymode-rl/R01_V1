from pathlib import Path
import sys
H=Path(__file__).resolve().parent

B=H.parent

sys.path.insert(0,str(B))

import practice_wiring as live
