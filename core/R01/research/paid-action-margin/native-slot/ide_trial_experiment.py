from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[3]

IDE = ROOT.parent / 'RBC IDE'

sys.path.insert(0, str(IDE / 'runtime'))

from engine.runtime.addressable_recurrent_memory import NativeSparseNetwork
from engine.runtime.native_executor_loader import load_native_executor
