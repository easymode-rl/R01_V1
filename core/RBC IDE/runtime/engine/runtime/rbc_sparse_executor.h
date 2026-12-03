#ifndef RBC_SPARSE_EXECUTOR_H
#define RBC_SPARSE_EXECUTOR_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RBC_NATIVE_EXECUTOR_ABI_VERSION 42u

typedef int (*rbc_sparse_tick_hook)(
    size_t cell_count, size_t input_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *current, const uint8_t *inputs, uint8_t *next,
    void *user_data);

int rbc_native_set_tick_hook(rbc_sparse_tick_hook hook, void *user_data);

enum rbc_native_status {
    RBC_NATIVE_OK = 0,
    RBC_NATIVE_NULL_POINTER = 1,
    RBC_NATIVE_NON_BINARY_INPUT = 2,
    RBC_NATIVE_SOURCE_OUT_OF_RANGE = 3,
    RBC_NATIVE_SIZE_OVERFLOW = 4,
    RBC_NATIVE_ALLOCATION_FAILURE = 5,
    RBC_NATIVE_TICK_LIMIT = 6,
    RBC_NATIVE_NO_OUTPUT = 7,
    RBC_NATIVE_NON_ASCII_OUTPUT = 8,
    RBC_NATIVE_MISSING_EOF = 9,
    RBC_NATIVE_STORAGE_ERROR = 10,
    RBC_NATIVE_STATE_INTEGRITY_ERROR = 11,
    RBC_NATIVE_NON_BINARY_STATE = 12,
    RBC_NATIVE_STREAM_CAPACITY = 13,
    RBC_NATIVE_QUERY_GAP = 14,
    RBC_NATIVE_QUERY_NON_ASCII = 15,
    RBC_NATIVE_QUERY_EMPTY = 16,
    RBC_NATIVE_NON_ASCII_INPUT = 17,
    RBC_NATIVE_GRAPH_ARTIFACT_ERROR = 18,
    RBC_NATIVE_GRAPH_ARTIFACT_MISSING = 19
};

/* Return RBC_NATIVE_EXECUTOR_ABI_VERSION for runtime compatibility checks. */
uint32_t rbc_native_executor_abi_version(void);

/* Load a validated immutable graph artifact from the candidate SQLite file.
 * Returned arrays stay owned by the opaque handle until close; no graph
 * interpretation or network decisions occur in this loader. */
int rbc_graph_artifact_open(const char *database_path, const char *artifact_id,
                            void **artifact);
void rbc_graph_artifact_close(void *artifact);
const uint8_t *rbc_graph_artifact_metadata(void *artifact, size_t *length);
size_t rbc_graph_artifact_cell_count(void *artifact);
size_t rbc_graph_artifact_input_count(void *artifact);
size_t rbc_graph_artifact_output_valid(void *artifact);
size_t rbc_graph_artifact_owner_count(void *artifact);
size_t rbc_graph_artifact_unit_cells(void *artifact);
size_t rbc_graph_artifact_recurrent_edges(void *artifact);
size_t rbc_graph_artifact_input_edges(void *artifact);
const int32_t *rbc_graph_artifact_thresholds(void *artifact);
const size_t *rbc_graph_artifact_recurrent_offsets(void *artifact);
const uint32_t *rbc_graph_artifact_recurrent_sources(void *artifact);
const int32_t *rbc_graph_artifact_recurrent_weights(void *artifact);
const size_t *rbc_graph_artifact_input_offsets(void *artifact);
const uint32_t *rbc_graph_artifact_input_sources(void *artifact);
const int32_t *rbc_graph_artifact_input_weights(void *artifact);
const size_t *rbc_graph_artifact_reverse_offsets(void *artifact);
const uint32_t *rbc_graph_artifact_reverse_targets(void *artifact);

/* Opaque recurrent-state SQLite transaction. SQLite is loaded through its
 * stable C ABI at runtime so the candidate need not depend on Python's sqlite
 * module for ordinary state transport. The caller still supplies opaque RBC
 * bytes and integrity metadata; this API assigns no meaning to state bits. */
int rbc_state_txn_open(const char *database_path, void **transaction);
int rbc_state_txn_load(
    void *transaction, int slot, uint8_t *state, size_t state_capacity,
    size_t *state_length, size_t *owner_count, size_t *cell_count,
    int *exists
);
int rbc_state_txn_save(
    void *transaction, int slot, size_t owner_count, size_t cell_count,
    const uint8_t *state, size_t state_length
);
int rbc_state_txn_commit(void *transaction);
void rbc_state_txn_rollback(void *transaction);

/*
 * One synchronous threshold-network tick over target-major CSR arrays.
 * recurrent_offsets and input_offsets each have cell_count + 1 entries.
 * recurrent_sources/weights are indexed by recurrent_offsets; source indices
 * address state. input_sources/weights are indexed by input_offsets; source
 * indices address inputs. next_state must not alias state or inputs.
 */
int rbc_sparse_step(
    size_t cell_count,
    size_t input_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *state,
    const uint8_t *inputs,
    uint8_t *next_state
);

/* Compare dense synchronous execution with an exact recurrent active-set
 * execution for one complete input sequence. This is a benchmark/verification
 * primitive: it returns RBC_NATIVE_NO_OUTPUT on the first state mismatch and
 * never changes graph semantics. */
int rbc_sparse_compare_sequence_event_driven(
    size_t cell_count,
    size_t input_count,
    size_t frame_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets,
    const uint32_t *reverse_targets,
    const uint8_t *initial_state,
    const uint8_t *inputs,
    uint8_t *final_state,
    size_t *active_evaluations,
    size_t *mismatch_frame
);

/* Run a bounded frame sequence while counting the cells evaluated and the
 * state transitions. This is diagnostic instrumentation only: it returns the
 * same final state as rbc_sparse_run_final and assigns no graph meaning. */
int rbc_sparse_run_profile(
    size_t cell_count,
    size_t input_count,
    size_t frame_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *initial_state,
    const uint8_t *input_frames,
    uint8_t *final_state,
    uint64_t *evaluated_cells,
    uint64_t *changed_cells
);

/*
 * Run an exact sequence of input frames without returning to the caller
 * between ticks. Input frames are frame-major [frame_count][input_count]; the
 * result trace must not alias inputs; it is frame-major [frame_count][cell_count] and contains the
 * state after each synchronous tick. initial_state is read-only and is not
 * included in state_trace. This is mechanical batching only: no input meaning
 * or output selection is inferred by the executor.
 */
int rbc_sparse_run_sequence(
    size_t cell_count,
    size_t input_count,
    size_t frame_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *initial_state,
    const uint8_t *input_frames,
    uint8_t *state_trace
);

/* Same sequence semantics, retaining only the final state in bounded scratch. */
int rbc_sparse_run_final(
    size_t cell_count,
    size_t input_count,
    size_t frame_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *initial_state,
    const uint8_t *input_frames,
    uint8_t *final_state
);

/* Encode an external ASCII command into the declared recurrent input-frame
 * protocol and execute it. Frame scheduling is mechanical; the graph decides
 * command meaning. */
int rbc_sparse_run_ascii_command(
    size_t cell_count, size_t input_count, size_t byte_count,
    size_t maximum_command_bytes,
    size_t reset_ticks, size_t end_ticks, size_t settle_ticks,
    const uint32_t *ascii_bit_inputs, size_t reset_input, size_t end_input,
    size_t char_valid_input, size_t stream_reset_input,
    size_t stream_ascii_reset_input, const uint8_t *ascii_bytes,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *initial_state, uint8_t *final_state
);

/*
 * Repeatedly apply one constant input frame until the designated recurrent
 * cell becomes 1 or max_ticks have executed. This is a mechanical executor
 * watchdog: done_cell is an RBC state index supplied by the caller; the
 * executor assigns no semantic meaning to it. final_state receives the last
 * state even when RBC_NATIVE_TICK_LIMIT is returned. ticks_executed is always
 * written on a valid call. Buffers must not alias one another.
 */
int rbc_sparse_run_until_signal(
    size_t cell_count,
    size_t input_count,
    size_t done_cell,
    size_t max_ticks,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *initial_state,
    const uint8_t *inputs,
    uint8_t *final_state,
    size_t *ticks_executed
);

/*
 * Exact constant-input run-until using reverse recurrent CSR to update only
 * targets downstream of cells changed on the preceding tick. The first tick
 * evaluates the complete network; all later updates preserve synchronous
 * threshold semantics. Reverse arrays use source-major CSR and contain one
 * target entry for each recurrent edge.
 */
int rbc_sparse_run_until_signal_event_driven(
    size_t cell_count,
    size_t input_count,
    size_t done_cell,
    size_t max_ticks,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets,
    const uint32_t *reverse_targets,
    const uint8_t *initial_state,
    const uint8_t *inputs,
    uint8_t *final_state,
    size_t *ticks_executed
);

/* Exact constant-input run-until for any one of a small set of recurrent
 * request/ready rails. The executor only advances ticks and observes the
 * declared rails; it does not interpret their meaning. */
int rbc_sparse_run_until_any_signal(
    size_t cell_count,
    size_t input_count,
    const uint32_t *signal_cells,
    size_t signal_count,
    size_t max_ticks,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *initial_state,
    const uint8_t *inputs,
    uint8_t *final_state,
    size_t *ticks_executed
);

/* Execute a stream of recurrent transactions in one native call. Each
 * operation first applies its explicit frame range, then holds settle_inputs
 * until done_cells[op] becomes 1 (or max_settle_ticks expires). Readout cells
 * are sampled only after recurrent completion. Graph validation and scratch
 * allocation happen once for the complete batch. Inputs remain opaque frames;
 * the executor assigns no meaning to them. */
int rbc_sparse_run_event_batch(
    size_t cell_count, size_t input_count, size_t operation_count,
    size_t explicit_frame_count, size_t readout_count, size_t max_settle_ticks,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const size_t *operation_frame_offsets, const uint8_t *explicit_frames,
    const uint8_t *settle_inputs, const uint32_t *done_cells,
    const uint32_t *readout_cells, const uint8_t *initial_state,
    uint8_t *final_state, size_t *operation_ticks,
    uint8_t *readout_values, size_t *completed_operations
);

/* Append external ASCII bytes to the recurrent Hamming-3 symbol stream.
 * ASCII-to-codeword conversion and writer strobes are boundary/executor
 * mechanics; recurrent cursor, ownership, phase timing, and stored state are
 * still computed by the supplied RBC graph. */
int rbc_sparse_stream_write_ascii(
    size_t cell_count, size_t input_count, size_t maximum_ascii_bytes,
    size_t stream_reset_input, size_t stream_append_input,
    size_t stream_replace_input, size_t stream_write_input,
    size_t stream_end_input, int append,
    const uint32_t *stream_code_inputs, size_t ready_cell,
    size_t overflow_cell, size_t end_valid_cell,
    const uint8_t *ascii_bytes, size_t byte_count,
    const uint8_t *idle_inputs,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const uint8_t *initial_state, uint8_t *final_state
);

/* If the designated RBC request cell is active, read the recurrently captured
 * ASCII query slots and append them through the recurrent stream writer.
 * Query slot indices are wiring metadata only; the executor does not interpret
 * the bytes or their meaning. If no request is active, final_state is copied
 * unchanged and appended is zero. */
int rbc_sparse_append_requested_ascii(
    size_t cell_count, size_t input_count, size_t maximum_ascii_bytes,
    size_t request_cell, size_t query_capacity,
    const uint32_t *query_one_cells, const uint32_t *query_filled_cells,
    size_t stream_reset_input, size_t stream_append_input,
    size_t stream_replace_input, size_t stream_write_input,
    size_t stream_end_input, const uint32_t *stream_code_inputs,
    size_t ready_cell, size_t overflow_cell, size_t end_valid_cell,
    const uint8_t *idle_inputs,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const uint8_t *initial_state, uint8_t *final_state,
    size_t *payload_length, int *appended
);

/* Execute the response protocol selected by a recurrent request cell. The
 * executor only interprets the supplied control/readout cell indices as a
 * transport contract; it does not parse or choose the response content.
 * stream mode runs recurrent event reads through EOF. Fixed mode waits for
 * operation_done, snapshots that persistent state, advances a readout copy,
 * and extracts recurrently marked fixed response slots. */
int rbc_sparse_run_recurrent_response(
    size_t cell_count, size_t input_count,
    size_t stream_request_cell, size_t operation_done_cell,
    size_t stream_event_cell, size_t stream_valid_cell,
    size_t stream_done_cell, const uint32_t *stream_ascii_bit_cells,
    size_t stream_operation_count, size_t stream_max_settle_ticks,
    size_t operation_max_ticks,
    size_t fixed_slot_count, const uint32_t *fixed_valid_cells,
    const uint32_t *fixed_ascii_bit_cells,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const uint8_t *initial_state, const uint32_t *idle_ascii_input_cells,
    size_t idle_char_valid_input, int idle_char_valid_level,
    uint8_t idle_ascii_value,
    uint8_t *persistent_state, uint8_t *response_bytes,
    size_t response_capacity, size_t *response_length
);

/* Same transport protocol, with an optional recurrently requested second
 * stream pass. The executor checks rescan_request_cell after pass one; if the
 * cell is high it mechanically rearms the stream and runs pass two. It does
 * not choose records or content. */
int rbc_sparse_run_recurrent_response_with_rescan(
    size_t cell_count, size_t input_count,
    size_t stream_request_cell, size_t operation_done_cell,
    size_t stream_event_cell, size_t stream_valid_cell,
    size_t stream_done_cell, const uint32_t *stream_ascii_bit_cells,
    size_t stream_operation_count, size_t stream_max_settle_ticks,
    size_t operation_max_ticks,
    size_t fixed_slot_count, const uint32_t *fixed_valid_cells,
    const uint32_t *fixed_ascii_bit_cells,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const uint8_t *initial_state, const uint32_t *idle_ascii_input_cells,
    size_t idle_char_valid_input, int idle_char_valid_level,
    uint8_t idle_ascii_value,
    size_t rescan_request_cell, size_t stream_rearm_input,
    size_t stream_decoder_reset_input, size_t stream_read_all_input,
    uint8_t *persistent_state, uint8_t *response_bytes,
    size_t response_capacity, size_t *response_length
);

/* Opaque wiring/protocol contract for one complete developmental Binarybot
 * interaction. This groups executor mechanics only; all request/meaning
 * signals are recurrent cells in the supplied graph. */
typedef struct {
    size_t command_maximum_ascii_bytes;
    size_t command_reset_ticks, command_end_ticks, command_settle_ticks;
    const uint32_t *command_ascii_bit_inputs;
    size_t command_reset_input, command_end_input, command_char_valid_input;
    size_t command_stream_reset_input, command_stream_ascii_reset_input;
    size_t append_maximum_ascii_bytes, append_request_cell;
    size_t clear_request_cell, query_capacity;
        size_t accepted_legacy_cell_counts[12];
    const uint32_t *query_one_cells, *query_filled_cells;
    size_t stream_reset_input, stream_append_input, stream_replace_input;
    size_t stream_write_input, stream_end_input;
    const uint32_t *stream_code_inputs;
    size_t stream_ready_cell, stream_overflow_cell, stream_end_valid_cell;
    uint32_t response_idle_ascii_input_cells[7];
    size_t response_idle_char_valid_input;
    int response_idle_char_valid_level;
    uint8_t response_idle_ascii_value;
    size_t stream_request_cell, operation_done_cell, stream_event_cell;
    size_t stream_valid_cell, stream_done_cell;
    const uint32_t *stream_ascii_output_bit_cells;
    size_t stream_operation_count, stream_max_settle_ticks;
    size_t operation_max_ticks, fixed_slot_count;
    const uint32_t *fixed_valid_cells, *fixed_ascii_bit_cells;
    size_t response_capacity;
    size_t stream_ascii_reset_input, stream_read_all_input;
    int legacy_state_slot;
    size_t legacy_owner_state_offset, current_owner_state_offset;
    size_t owner_unit_cell_count;
    const uint32_t *legacy_owner_local_to_current;
    size_t memory_page_count;
    int memory_page_metadata_slot;
    const uint32_t *memory_page_selected_cells;
    const uint32_t *memory_page_requested_cells;
    size_t memory_page_select_route;
    const uint32_t *memory_page_request_event_cells;
    const uint32_t *memory_page_authorized_cells;
    const uint32_t *memory_page_committed_selected_cells;
    size_t request_remember_cell, request_recall_cell, request_revoke_cell;
    size_t unsupported_done_cell;
    size_t recognized_request_cell;
    size_t replace_done_cell;
    size_t find_request_cell, find_pair_request_cell;
    size_t lookup_pair_request_cell, lookup_triple_request_cell;
    size_t request_pair_xor_cell, request_pair_equal_cell;
    size_t request_pair_operation_cell;
    size_t frame_clear_cell;
    size_t behavior_output_valid_cell;
    const uint32_t *behavior_output_bit_cells;
    uint8_t *behavior_output_values;
    const uint32_t *behavior_flag_cells;
    uint8_t *behavior_flag_values;
    size_t behavior_hostile_source_count;
    const uint32_t *behavior_hostile_sources;
} rbc_binarybot_interaction_config;

int rbc_sparse_run_binarybot_interaction(
    size_t cell_count, size_t input_count, size_t command_byte_count,
    const uint8_t *command_ascii_bytes,
    const rbc_binarybot_interaction_config *config,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const uint8_t *initial_state, uint8_t *persistent_state,
    uint8_t *response_bytes, size_t *response_length
);

/* Load opaque recurrent state, execute one interaction, and atomically save
 * the resulting recurrent state. This is the normal current-layout path;
 * schema migration remains an explicit offline compatibility operation. */
int rbc_sparse_run_binarybot_transaction(
    const char *database_path, int slot, size_t owner_count,
    size_t cell_count, size_t input_count, size_t command_byte_count,
    const uint8_t *command_ascii_bytes,
    const rbc_binarybot_interaction_config *config,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    uint8_t *persistent_state_out, uint8_t *response_bytes,
    size_t *response_length
);

/* Persist one explicit external stream write through the same opaque native
 * state transaction. The append/replacement choice is an I/O control; cursor,
 * ownership, and recurrent cell changes remain governed by the RBC graph. */
int rbc_sparse_stream_write_transaction(
    const char *database_path, int slot, size_t owner_count,
    size_t cell_count, size_t input_count, size_t byte_count, int append,
    const uint8_t *ascii_bytes,
    const rbc_binarybot_interaction_config *config,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets
);

/* Atomically arm, read to recurrent EOF, re-arm, and persist the opaque stream
 * state. The native layer transports recurrently produced ASCII bytes only. */
int rbc_sparse_stream_recall_transaction(
    const char *database_path, int slot, size_t owner_count,
    size_t cell_count, size_t input_count,
    const rbc_binarybot_interaction_config *config,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    uint8_t *persistent_state_out, uint8_t *response_bytes,
    size_t *response_length
);

/*
 * One synchronous tick across independent copies of one graph. State layout
 * is owner-major [owner_count][cell_count], input layout is owner-major
 * [owner_count][input_count], and next_state must not alias state or inputs.
 */
int rbc_replicated_sparse_step(
    size_t owner_count,
    size_t cell_count,
    size_t input_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *state,
    const uint8_t *owner_inputs,
    uint8_t *next_state
);

#ifdef __cplusplus
}
#endif

#endif
