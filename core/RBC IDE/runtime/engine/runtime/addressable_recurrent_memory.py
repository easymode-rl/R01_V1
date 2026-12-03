import array
import ctypes
from typing import Sequence
def _pointer(values: array.array, ctype):
    if isinstance(values, ctypes._Pointer):
        return values
    if not values:
        return ctypes.POINTER(ctype)()
    return ctypes.cast(values.buffer_info()[0], ctypes.POINTER(ctype))

class NativeSparseNetwork:
    """Compile a dense recurrent artifact to CSR for native parser ticking."""

    def __init__(self, lib, network: dict):
        self.lib = lib
        self.thresholds = array.array("i", map(int, network["thresholds"]))
        self.cell_count = len(self.thresholds)
        self.input_count = len(network["input_weights"])
        self.recurrent_offsets = array.array("Q", [0])
        self.recurrent_sources = array.array("I")
        self.recurrent_weights = array.array("i")
        self.input_offsets = array.array("Q", [0])
        self.input_sources = array.array("I")
        self.input_weights = array.array("i")
        for target, row in enumerate(network["weights"]):
            for source, weight in enumerate(row):
                if weight:
                    self.recurrent_sources.append(source)
                    self.recurrent_weights.append(int(weight))
            self.recurrent_offsets.append(len(self.recurrent_sources))
            for source, row in enumerate(network["input_weights"]):
                weight = row[target]
                if weight:
                    self.input_sources.append(source)
                    self.input_weights.append(int(weight))
            self.input_offsets.append(len(self.input_sources))

    def step(self, state: Sequence[int], inputs: Sequence[int]) -> list[int]:
        if len(state) != self.cell_count or len(inputs) != self.input_count:
            raise ValueError("state/input dimensions do not match compiled RBC network")
        if any(bit not in (0, 1) for bit in state) or any(
                bit not in (0, 1) for bit in inputs):
            raise ValueError("RBC state and inputs must be binary")
        next_state = bytearray(self.cell_count)
        c_u8 = ctypes.c_uint8
        status = self.lib.rbc_sparse_step(
            self.cell_count, self.input_count,
            _pointer(self.thresholds, ctypes.c_int32),
            _pointer(self.recurrent_offsets, ctypes.c_size_t),
            _pointer(self.recurrent_sources, ctypes.c_uint32),
            _pointer(self.recurrent_weights, ctypes.c_int32),
            _pointer(self.input_offsets, ctypes.c_size_t),
            _pointer(self.input_sources, ctypes.c_uint32),
            _pointer(self.input_weights, ctypes.c_int32),
            (c_u8 * self.cell_count)(*state),
            (c_u8 * self.input_count)(*inputs),
            (c_u8 * self.cell_count).from_buffer(next_state),
        )
        if status != 0:
            raise RuntimeError(f"native RBC executor rejected parser tick with status {status}")
        return list(next_state)

    def run_sequence(self, state: Sequence[int], frames: Sequence[Sequence[int]]) -> list[list[int]]:
        """Run a frame-major input sequence in one native ABI call.

        Python frames the external inputs and consumes the returned trace; the
        C executor performs each declared synchronous threshold tick.
        """
        if len(state) != self.cell_count:
            raise ValueError("initial state dimension does not match compiled RBC network")
        if any(bit not in (0, 1) for bit in state):
            raise ValueError("RBC initial state must be binary")
        frame_count = len(frames)
        for frame in frames:
            if len(frame) != self.input_count or any(bit not in (0, 1) for bit in frame):
                raise ValueError("RBC input frame has invalid dimensions or non-binary values")
        if frame_count == 0:
            return []

        initial = array.array("B", state)
        input_values = array.array("B", (bit for frame in frames for bit in frame))
        trace = bytearray(frame_count * self.cell_count)
        c_u8 = ctypes.c_uint8
        status = self.lib.rbc_sparse_run_sequence(
            self.cell_count, self.input_count, frame_count,
            _pointer(self.thresholds, ctypes.c_int32),
            _pointer(self.recurrent_offsets, ctypes.c_size_t),
            _pointer(self.recurrent_sources, ctypes.c_uint32),
            _pointer(self.recurrent_weights, ctypes.c_int32),
            _pointer(self.input_offsets, ctypes.c_size_t),
            _pointer(self.input_sources, ctypes.c_uint32),
            _pointer(self.input_weights, ctypes.c_int32),
            _pointer(initial, c_u8), _pointer(input_values, c_u8),
            (c_u8 * len(trace)).from_buffer(trace),
        )
        if status != 0:
            raise RuntimeError(f"native RBC sequence executor rejected frames with status {status}")
        return [list(trace[offset:offset + self.cell_count])
                for offset in range(0, len(trace), self.cell_count)]
