"""Production chooser ABI backed by the proved Role #12 sparse role."""
from shadow_chooser import Chooser as StockChooser, Graph, NativeSparseNetwork, sparse_args
from role12_0662 import get

class Chooser(StockChooser):
    def __init__(self,lib):
        self.graph=get(lib)
        # The separate prediction-polarity reader remains the installed role.
        self.graph.lib=lib
        self.read=NativeSparseNetwork(lib,{'thresholds':[0,-2,1],
            'weights':[[0,0,0],[0,0,0],[1,1,0]],'input_weights':[[1,-1,0],[1,-1,0]]})

    def choose(self,calibration,labels):
        return self.graph.choose(calibration,labels)
