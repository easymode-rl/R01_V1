import ctypes
import hashlib
import os
import platform
import shlex
import subprocess
import tempfile
from pathlib import Path
ABI_VERSION = 42

FLAGS = ("-O3", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared")

class BinarybotInteractionConfig(ctypes.Structure):
    """Opaque port/protocol wiring for one native interaction call."""

    _fields_ = [
        ("command_maximum_ascii_bytes", ctypes.c_size_t),
        ("command_reset_ticks", ctypes.c_size_t),
        ("command_end_ticks", ctypes.c_size_t),
        ("command_settle_ticks", ctypes.c_size_t),
        ("command_ascii_bit_inputs", ctypes.POINTER(ctypes.c_uint32)),
        ("command_reset_input", ctypes.c_size_t),
        ("command_end_input", ctypes.c_size_t),
        ("command_char_valid_input", ctypes.c_size_t),
        ("command_stream_reset_input", ctypes.c_size_t),
        ("command_stream_ascii_reset_input", ctypes.c_size_t),
        ("append_maximum_ascii_bytes", ctypes.c_size_t),
        ("append_request_cell", ctypes.c_size_t),
        ("clear_request_cell", ctypes.c_size_t),
        ("query_capacity", ctypes.c_size_t),
        ("accepted_legacy_cell_counts", ctypes.c_size_t * 12),
        ("query_one_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("query_filled_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("stream_reset_input", ctypes.c_size_t),
        ("stream_append_input", ctypes.c_size_t),
        ("stream_replace_input", ctypes.c_size_t),
        ("stream_write_input", ctypes.c_size_t),
        ("stream_end_input", ctypes.c_size_t),
        ("stream_code_inputs", ctypes.POINTER(ctypes.c_uint32)),
        ("stream_ready_cell", ctypes.c_size_t),
        ("stream_overflow_cell", ctypes.c_size_t),
        ("stream_end_valid_cell", ctypes.c_size_t),
        ("response_idle_ascii_input_cells", ctypes.c_uint32 * 7),
        ("response_idle_char_valid_input", ctypes.c_size_t),
        ("response_idle_char_valid_level", ctypes.c_int),
        ("response_idle_ascii_value", ctypes.c_uint8),
        ("stream_request_cell", ctypes.c_size_t),
        ("operation_done_cell", ctypes.c_size_t),
        ("stream_event_cell", ctypes.c_size_t),
        ("stream_valid_cell", ctypes.c_size_t),
        ("stream_done_cell", ctypes.c_size_t),
        ("stream_ascii_output_bit_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("stream_operation_count", ctypes.c_size_t),
        ("stream_max_settle_ticks", ctypes.c_size_t),
        ("operation_max_ticks", ctypes.c_size_t),
        ("fixed_slot_count", ctypes.c_size_t),
        ("fixed_valid_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("fixed_ascii_bit_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("response_capacity", ctypes.c_size_t),
        ("stream_ascii_reset_input", ctypes.c_size_t),
        ("stream_read_all_input", ctypes.c_size_t),
        ("legacy_state_slot", ctypes.c_int),
        ("legacy_owner_state_offset", ctypes.c_size_t),
        ("current_owner_state_offset", ctypes.c_size_t),
        ("owner_unit_cell_count", ctypes.c_size_t),
        ("legacy_owner_local_to_current", ctypes.POINTER(ctypes.c_uint32)),
        ("memory_page_count", ctypes.c_size_t),
        ("memory_page_metadata_slot", ctypes.c_int),
        ("memory_page_selected_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("memory_page_requested_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("memory_page_select_route", ctypes.c_size_t),
        ("memory_page_request_event_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("memory_page_authorized_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("memory_page_committed_selected_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("request_remember_cell", ctypes.c_size_t),
        ("request_recall_cell", ctypes.c_size_t),
        ("request_revoke_cell", ctypes.c_size_t),
        ("unsupported_done_cell", ctypes.c_size_t),
        ("recognized_request_cell", ctypes.c_size_t),
        ("replace_done_cell", ctypes.c_size_t),
        ("find_request_cell", ctypes.c_size_t),
        ("find_pair_request_cell", ctypes.c_size_t),
        ("lookup_pair_request_cell", ctypes.c_size_t),
        ("lookup_triple_request_cell", ctypes.c_size_t),
        ("request_pair_xor_cell", ctypes.c_size_t),
        ("request_pair_equal_cell", ctypes.c_size_t),
        ("request_pair_operation_cell", ctypes.c_size_t),
        ("frame_clear_cell", ctypes.c_size_t),
        ("behavior_output_valid_cell", ctypes.c_size_t),
        ("behavior_output_bit_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("behavior_output_values", ctypes.POINTER(ctypes.c_uint8)),
        ("behavior_flag_cells", ctypes.POINTER(ctypes.c_uint32)),
        ("behavior_flag_values", ctypes.POINTER(ctypes.c_uint8)),
        ("behavior_hostile_source_count", ctypes.c_size_t),
        ("behavior_hostile_sources", ctypes.POINTER(ctypes.c_uint32)),
    ]

def _configure(library: ctypes.CDLL) -> ctypes.CDLL:
    p_i32 = ctypes.POINTER(ctypes.c_int32)
    p_u32 = ctypes.POINTER(ctypes.c_uint32)
    p_size = ctypes.POINTER(ctypes.c_size_t)
    p_u8 = ctypes.POINTER(ctypes.c_uint8)
    p_u64 = ctypes.POINTER(ctypes.c_uint64)
    library.rbc_native_executor_abi_version.restype = ctypes.c_uint32
    version = int(library.rbc_native_executor_abi_version())
    if version != ABI_VERSION:
        raise RuntimeError(
            f"native RBC executor ABI mismatch: expected {ABI_VERSION}, got {version}")
    library.rbc_graph_artifact_open.restype = ctypes.c_int
    library.rbc_graph_artifact_open.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p),
    ]
    library.rbc_graph_artifact_close.restype = None
    library.rbc_graph_artifact_close.argtypes = [ctypes.c_void_p]
    library.rbc_graph_artifact_metadata.restype = p_u8
    library.rbc_graph_artifact_metadata.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
    ]
    for name in (
        "cell_count", "input_count", "output_valid", "owner_count",
        "unit_cells", "recurrent_edges", "input_edges",
    ):
        function = getattr(library, f"rbc_graph_artifact_{name}")
        function.restype = ctypes.c_size_t
        function.argtypes = [ctypes.c_void_p]
    for name, pointer_type in (
        ("thresholds", p_i32),
        ("recurrent_offsets", p_size),
        ("recurrent_sources", p_u32),
        ("recurrent_weights", p_i32),
        ("input_offsets", p_size),
        ("input_sources", p_u32),
        ("input_weights", p_i32),
        ("reverse_offsets", p_size),
        ("reverse_targets", p_u32),
    ):
        function = getattr(library, f"rbc_graph_artifact_{name}")
        function.restype = pointer_type
        function.argtypes = [ctypes.c_void_p]
    library.rbc_sparse_step.restype = ctypes.c_int
    library.rbc_sparse_step.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_i32, p_u8, p_u8, p_u8,
    ]
    library.rbc_sparse_run_sequence.restype = ctypes.c_int
    library.rbc_sparse_run_sequence.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32, p_u8, p_u8, p_u8,
    ]
    library.rbc_sparse_compare_sequence_event_driven.restype = ctypes.c_int
    library.rbc_sparse_compare_sequence_event_driven.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u8, p_u8, p_size, p_size,
    ]
    library.rbc_sparse_run_profile.restype = ctypes.c_int
    library.rbc_sparse_run_profile.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32, p_u8, p_u8,
        p_u8, p_u64, p_u64,
    ]
    library.rbc_sparse_run_final.restype = ctypes.c_int
    library.rbc_sparse_run_final.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32, p_u8, p_u8, p_u8,
    ]
    library.rbc_sparse_run_ascii_command.restype = ctypes.c_int
    library.rbc_sparse_run_ascii_command.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        p_u32, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, p_u8, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32, p_u8, p_u8,
    ]
    library.rbc_sparse_run_until_signal.restype = ctypes.c_int
    library.rbc_sparse_run_until_signal.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        p_i32, p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_u8, p_u8, p_u8, p_size,
    ]
    library.rbc_sparse_run_until_signal_event_driven.restype = ctypes.c_int
    library.rbc_sparse_run_until_signal_event_driven.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        p_i32, p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u8, p_u8, p_size,
    ]
    library.rbc_sparse_run_until_any_signal.restype = ctypes.c_int
    library.rbc_sparse_run_until_any_signal.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, p_u32, ctypes.c_size_t,
        ctypes.c_size_t, p_i32, p_size, p_u32, p_i32, p_size, p_u32,
        p_i32, p_u8, p_u8, p_u8, p_size,
    ]
    library.rbc_sparse_run_event_batch.restype = ctypes.c_int
    library.rbc_sparse_run_event_batch.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_size, p_u8, p_u8, p_u32,
        p_u32, p_u8, p_u8, p_size, p_u8, p_size,
    ]
    library.rbc_sparse_stream_write_ascii.restype = ctypes.c_int
    library.rbc_sparse_stream_write_ascii.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_int,
        p_u32, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        p_u8, ctypes.c_size_t, p_u8, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_u8, p_u8,
    ]
    library.rbc_sparse_append_requested_ascii.restype = ctypes.c_int
    library.rbc_sparse_append_requested_ascii.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, p_u32, p_u32,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, p_u32,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_u8,
        p_i32, p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u8, p_size, ctypes.POINTER(ctypes.c_int),
    ]
    library.rbc_sparse_run_recurrent_response.restype = ctypes.c_int
    library.rbc_sparse_run_recurrent_response.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_u32,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        p_u32, p_u32, p_i32, p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u32, ctypes.c_size_t, ctypes.c_int,
        ctypes.c_uint8, p_u8, p_u8, ctypes.c_size_t, p_size,
    ]
    library.rbc_sparse_run_recurrent_response_with_rescan.restype = ctypes.c_int
    library.rbc_sparse_run_recurrent_response_with_rescan.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_u32,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        p_u32, p_u32, p_i32, p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u32, ctypes.c_size_t, ctypes.c_int,
        ctypes.c_uint8, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t,
        p_u8, p_u8, ctypes.c_size_t, p_size,
    ]
    library.rbc_sparse_run_binarybot_interaction.restype = ctypes.c_int
    library.rbc_sparse_run_binarybot_interaction.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_u8,
        ctypes.POINTER(BinarybotInteractionConfig), p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u8, p_u8, p_size,
    ]
    library.rbc_sparse_run_binarybot_transaction.restype = ctypes.c_int
    library.rbc_sparse_run_binarybot_transaction.argtypes = [
        ctypes.c_char_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, p_u8,
        ctypes.POINTER(BinarybotInteractionConfig), p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32, p_u8, p_u8, p_size,
    ]
    library.rbc_sparse_stream_write_transaction.restype = ctypes.c_int
    library.rbc_sparse_stream_write_transaction.argtypes = [
        ctypes.c_char_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_int, p_u8,
        ctypes.POINTER(BinarybotInteractionConfig), p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32,
        p_size, p_u32,
    ]
    library.rbc_sparse_stream_recall_transaction.restype = ctypes.c_int
    library.rbc_sparse_stream_recall_transaction.argtypes = [
        ctypes.c_char_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.POINTER(BinarybotInteractionConfig), p_i32,
        p_size, p_u32, p_i32, p_size, p_u32, p_i32, p_size, p_u32,
        p_u8, p_u8, p_size,
    ]
    library.rbc_replicated_sparse_step.restype = ctypes.c_int
    library.rbc_replicated_sparse_step.argtypes = [
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, p_i32, p_size,
        p_u32, p_i32, p_size, p_u32, p_i32, p_u8, p_u8, p_u8,
    ]
    library.rbc_state_txn_open.restype = ctypes.c_int
    library.rbc_state_txn_open.argtypes = [ctypes.c_char_p,
                                           ctypes.POINTER(ctypes.c_void_p)]
    library.rbc_state_txn_load.restype = ctypes.c_int
    library.rbc_state_txn_load.argtypes = [
        ctypes.c_void_p, ctypes.c_int, p_u8, ctypes.c_size_t,
        p_size, p_size, p_size, ctypes.POINTER(ctypes.c_int),
    ]
    library.rbc_state_txn_save.restype = ctypes.c_int
    library.rbc_state_txn_save.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_size_t,
        p_u8, ctypes.c_size_t,
    ]
    library.rbc_state_txn_commit.restype = ctypes.c_int
    library.rbc_state_txn_commit.argtypes = [ctypes.c_void_p]
    library.rbc_state_txn_rollback.restype = None
    library.rbc_state_txn_rollback.argtypes = [ctypes.c_void_p]
    return library

def _openmp_available(compiler: list[str]) -> bool:
    """Return whether this compiler can build the Linux OpenMP executor."""
    try:
        result = subprocess.run(
            [*compiler, "-fopenmp", "-dM", "-E", "-x", "c", "/dev/null"],
            check=False, text=True, capture_output=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and "_OPENMP" in result.stdout

def _build_cached(cache_dir: str | os.PathLike[str] | None = None) -> Path:
    runtime_dir = Path(__file__).resolve().parent
    source = runtime_dir / "rbc_sparse_executor.c"
    header = runtime_dir / "rbc_sparse_executor.h"
    if not source.is_file() or not header.is_file():
        raise RuntimeError("native RBC executor source/header is missing from the IDE")

    compiler = shlex.split(os.environ.get("CC", "cc"))
    if not compiler:
        raise RuntimeError("CC must name a native C compiler")
    try:
        version_result = subprocess.run(
            [*compiler, "--version"], check=True, text=True,
            capture_output=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"cannot inspect native C compiler {compiler[0]!r}: {exc}") from exc
    compiler_identity = (version_result.stdout or version_result.stderr).splitlines()[0]

    if os.name != "posix":
        raise RuntimeError("automatic native executor build currently supports POSIX hosts")
    suffix = ".dylib" if platform.system() == "Darwin" else ".so"
    openmp_setting = os.environ.get("LUNA_RBC_NATIVE_OPENMP")
    openmp = platform.system() == "Linux" and (
        openmp_setting == "1" or
        (openmp_setting not in {"0", "false", "off"} and
         _openmp_available(compiler))
    )
    if openmp and "OMP_NUM_THREADS" not in os.environ:
        # Avoid letting large-core-count hosts launch hundreds of threads for
        # each tick. Keep the standing lab safety cap of three native worker
        # threads per job; callers can explicitly choose a lower count.
        os.environ["OMP_NUM_THREADS"] = str(min(3, os.cpu_count() or 1))
    flags = (*FLAGS[:-1], "-dynamiclib") if suffix == ".dylib" else FLAGS
    link_flags = ("-ldl",) if platform.system() == "Linux" else ()
    if openmp:
        flags = (*flags[:-1], "-fopenmp", flags[-1])
    fingerprint = hashlib.sha256(
        source.read_bytes() + b"\0" + header.read_bytes() + b"\0" +
        compiler_identity.encode("utf-8") + b"\0" +
        (platform.platform() + "\0" + " ".join((*flags, *link_flags))).encode("utf-8")
    ).hexdigest()[:20]

    root = Path(cache_dir) if cache_dir is not None else Path(
        os.environ.get("LUNA_RBC_NATIVE_CACHE_DIR", "") or
        (Path(tempfile.gettempdir()) / "luna-rbc-native-executor"))
    build_dir = root / f"abi-{ABI_VERSION}"
    build_dir.mkdir(parents=True, exist_ok=True)
    target = build_dir / f"librbc_sparse_executor-{fingerprint}{suffix}"
    if target.is_file():
        _configure(ctypes.CDLL(str(target)))
        return target

    fd, raw_temp = tempfile.mkstemp(
        prefix=".native-executor-building-", suffix=suffix, dir=build_dir)
    os.close(fd)
    temp_path = Path(raw_temp)
    try:
        command = [*compiler, *flags, "-I", str(runtime_dir), str(source),
                   *link_flags, "-o", str(temp_path)]
        subprocess.run(command, check=True, text=True, capture_output=True, timeout=120)
        _configure(ctypes.CDLL(str(temp_path)))
        os.replace(temp_path, target)
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        temp_path.unlink(missing_ok=True)
        if isinstance(exc, RuntimeError):
            raise
        stderr = getattr(exc, "stderr", "")
        raise RuntimeError(f"native RBC executor build failed: {stderr or exc}") from exc
    return target

def load_native_executor(
    library_path: str | os.PathLike[str] | None = None,
    *,
    cache_dir: str | os.PathLike[str] | None = None,
) -> tuple[ctypes.CDLL, Path]:
    """Load an explicit library, or build/load the verified ABI into a cache.

    ``library_path='auto'`` requests the same deterministic IDE-local build as
    an omitted path. An explicit path is never rebuilt or silently replaced.
    """
    selected = library_path
    if selected is None:
        selected = os.environ.get("LUNA_RBC_NATIVE_EXECUTOR_LIBRARY")
    if selected is None or os.fspath(selected).strip().lower() in {"", "auto", "build"}:
        resolved = _build_cached(cache_dir)
    else:
        resolved = Path(selected).expanduser().resolve()
        if not resolved.is_file():
            raise RuntimeError(f"configured native RBC executor does not exist: {resolved}")
    try:
        return _configure(ctypes.CDLL(str(resolved))), resolved
    except OSError as exc:
        raise RuntimeError(f"could not load native RBC executor {resolved}: {exc}") from exc
