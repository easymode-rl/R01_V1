#include "rbc_sparse_executor.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

/* The Windows launcher adds the app-local library directories. */
#define dlopen(name, flags) ((void *)LoadLibraryExA((name), NULL, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS))
#define dlsym(library, symbol) ((void *)GetProcAddress((HMODULE)(library), (symbol)))
#define dlclose(library) (FreeLibrary((HMODULE)(library)) ? 0 : 1)
#else
#include <dlfcn.h>
#endif
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct sqlite3 sqlite3;
typedef struct sqlite3_stmt sqlite3_stmt;

typedef struct {
    void *library;
    unsigned long (*compress_bound)(unsigned long);
    int (*compress2)(unsigned char *, unsigned long *, const unsigned char *,
                     unsigned long, int);
    int (*uncompress)(unsigned char *, unsigned long *, const unsigned char *,
                      unsigned long);
} rbc_zlib_api;

typedef struct {
    void *library;
    int (*open_v2)(const char *, sqlite3 **, int, const char *);
    int (*close)(sqlite3 *);
    int (*exec)(sqlite3 *, const char *, int (*)(void *, int, char **, char **),
                void *, char **);
    int (*prepare_v2)(sqlite3 *, const char *, int, sqlite3_stmt **,
                      const char **);
    int (*bind_int)(sqlite3_stmt *, int, int);
    int (*bind_int64)(sqlite3_stmt *, int, int64_t);
    int (*bind_text)(sqlite3_stmt *, int, const char *, int,
                     void (*)(void *));
    int (*bind_blob)(sqlite3_stmt *, int, const void *, int,
                     void (*)(void *));
    int (*step)(sqlite3_stmt *);
    int (*column_int)(sqlite3_stmt *, int);
    int64_t (*column_int64)(sqlite3_stmt *, int);
    const void *(*column_blob)(sqlite3_stmt *, int);
    int (*column_bytes)(sqlite3_stmt *, int);
    int (*finalize)(sqlite3_stmt *);
    int (*busy_timeout)(sqlite3 *, int);
} rbc_sql_api;

typedef struct {
    rbc_sql_api sql;
    rbc_zlib_api zlib;
    sqlite3 *database;
} rbc_state_transaction;

#define RBC_SQLITE_OK 0
#define RBC_SQLITE_ROW 100
#define RBC_SQLITE_DONE 101
#define RBC_SQLITE_OPEN_READWRITE 0x00000002
#define RBC_SQLITE_OPEN_READONLY 0x00000001
#define RBC_SQLITE_OPEN_CREATE 0x00000004
#define RBC_SQLITE_OPEN_FULLMUTEX 0x00010000
#define RBC_SQLITE_TRANSIENT ((void (*)(void *))(intptr_t)-1)

static int rbc_load_zlib_api(rbc_zlib_api *api) {
    if (!api) return 0;
    memset(api, 0, sizeof(*api));
#if defined(__APPLE__)
    const char *names[] = {"libz.1.dylib", "libz.dylib", NULL};
#else
    #ifdef _WIN32
    const char *names[] = {"zlib1.dll", NULL};
#else
    const char *names[] = {"libz.so.1", "libz.so", NULL};
#endif
#endif
    for (size_t index = 0; names[index]; ++index) {
        api->library = dlopen(names[index], RTLD_NOW | RTLD_LOCAL);
        if (api->library) break;
    }
    if (!api->library) return 0;
    *(void **)(&api->compress_bound) = dlsym(api->library, "compressBound");
    *(void **)(&api->compress2) = dlsym(api->library, "compress2");
    *(void **)(&api->uncompress) = dlsym(api->library, "uncompress");
    if (!api->compress_bound || !api->compress2 || !api->uncompress) {
        dlclose(api->library);
        memset(api, 0, sizeof(*api));
        return 0;
    }
    return 1;
}

static uint32_t rbc_rotr32(uint32_t value, unsigned shift) {
    return (value >> shift) | (value << (32u - shift));
}

static void rbc_sha256_block(uint32_t hash[8], const uint8_t block[64]) {
    static const uint32_t constants[64] = {
        0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,
        0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
        0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,
        0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
        0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,
        0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
        0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,
        0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
        0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,
        0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
        0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,
        0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
        0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,
        0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
        0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,
        0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
    };
    uint32_t words[64];
    for (size_t index = 0; index < 16; ++index) {
        size_t offset = index * 4;
        words[index] = ((uint32_t)block[offset] << 24) |
                       ((uint32_t)block[offset + 1] << 16) |
                       ((uint32_t)block[offset + 2] << 8) |
                       (uint32_t)block[offset + 3];
    }
    for (size_t index = 16; index < 64; ++index) {
        uint32_t x = words[index - 15];
        uint32_t y = words[index - 2];
        uint32_t s0 = rbc_rotr32(x, 7) ^ rbc_rotr32(x, 18) ^ (x >> 3);
        uint32_t s1 = rbc_rotr32(y, 17) ^ rbc_rotr32(y, 19) ^ (y >> 10);
        words[index] = words[index - 16] + s0 + words[index - 7] + s1;
    }
    uint32_t a = hash[0], b = hash[1], c = hash[2], d = hash[3];
    uint32_t e = hash[4], f = hash[5], g = hash[6], h = hash[7];
    for (size_t index = 0; index < 64; ++index) {
        uint32_t sum1 = rbc_rotr32(e, 6) ^ rbc_rotr32(e, 11) ^ rbc_rotr32(e, 25);
        uint32_t choose = (e & f) ^ (~e & g);
        uint32_t t1 = h + sum1 + choose + constants[index] + words[index];
        uint32_t sum0 = rbc_rotr32(a, 2) ^ rbc_rotr32(a, 13) ^ rbc_rotr32(a, 22);
        uint32_t majority = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = sum0 + majority;
        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    hash[0] += a; hash[1] += b; hash[2] += c; hash[3] += d;
    hash[4] += e; hash[5] += f; hash[6] += g; hash[7] += h;
}

typedef struct {
    uint32_t hash[8];
    uint64_t total_bytes;
    uint8_t pending[64];
    size_t pending_length;
} rbc_sha256_context;

static void rbc_sha256_init(rbc_sha256_context *context) {
    static const uint32_t initial[8] = {
        0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,
        0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u
    };
    memcpy(context->hash, initial, sizeof(initial));
    context->total_bytes = 0;
    context->pending_length = 0;
}

static void rbc_sha256_update(rbc_sha256_context *context,
                              const uint8_t *data, size_t length) {
    if (!length) return;
    context->total_bytes += (uint64_t)length;
    if (context->pending_length) {
        size_t needed = 64 - context->pending_length;
        size_t take = length < needed ? length : needed;
        memcpy(context->pending + context->pending_length, data, take);
        context->pending_length += take;
        data += take;
        length -= take;
        if (context->pending_length == 64) {
            rbc_sha256_block(context->hash, context->pending);
            context->pending_length = 0;
        }
    }
    while (length >= 64) {
        rbc_sha256_block(context->hash, data);
        data += 64;
        length -= 64;
    }
    if (length) {
        memcpy(context->pending, data, length);
        context->pending_length = length;
    }
}

static void rbc_sha256_final(rbc_sha256_context *context, uint8_t digest[32]) {
    uint8_t tail[128] = {0};
    size_t remainder = context->pending_length;
    if (remainder) memcpy(tail, context->pending, remainder);
    tail[remainder] = 0x80u;
    size_t padded = remainder < 56 ? 64 : 128;
    uint64_t bit_length = context->total_bytes * 8u;
    for (size_t index = 0; index < 8; ++index)
        tail[padded - 1 - index] = (uint8_t)(bit_length >> (index * 8));
    rbc_sha256_block(context->hash, tail);
    if (padded == 128) rbc_sha256_block(context->hash, tail + 64);
    for (size_t index = 0; index < 8; ++index) {
        digest[index * 4] = (uint8_t)(context->hash[index] >> 24);
        digest[index * 4 + 1] = (uint8_t)(context->hash[index] >> 16);
        digest[index * 4 + 2] = (uint8_t)(context->hash[index] >> 8);
        digest[index * 4 + 3] = (uint8_t)context->hash[index];
    }
}

static void rbc_sha256(const uint8_t *data, size_t length, uint8_t digest[32]) {
    rbc_sha256_context context;
    rbc_sha256_init(&context);
    rbc_sha256_update(&context, data, length);
    rbc_sha256_final(&context, digest);
}

static int rbc_load_sqlite_api(rbc_sql_api *api) {
    #ifdef _WIN32
    const char *names[] = {"sqlite3.dll", NULL};
#else
    const char *names[] = {"libsqlite3.so.0", "libsqlite3.dylib", NULL};
#endif
    for (size_t index = 0; names[index]; ++index) {
        api->library = dlopen(names[index], RTLD_NOW | RTLD_LOCAL);
        if (api->library) break;
    }
    if (!api->library) return RBC_NATIVE_STORAGE_ERROR;
#define RBC_LOAD_SQLITE(field, symbol) do { \
    *(void **)(&api->field) = dlsym(api->library, symbol); \
    if (!api->field) return RBC_NATIVE_STORAGE_ERROR; \
} while (0)
    RBC_LOAD_SQLITE(open_v2, "sqlite3_open_v2");
    RBC_LOAD_SQLITE(close, "sqlite3_close");
    RBC_LOAD_SQLITE(exec, "sqlite3_exec");
    RBC_LOAD_SQLITE(prepare_v2, "sqlite3_prepare_v2");
    RBC_LOAD_SQLITE(bind_int, "sqlite3_bind_int");
    RBC_LOAD_SQLITE(bind_int64, "sqlite3_bind_int64");
    RBC_LOAD_SQLITE(bind_text, "sqlite3_bind_text");
    RBC_LOAD_SQLITE(bind_blob, "sqlite3_bind_blob");
    RBC_LOAD_SQLITE(step, "sqlite3_step");
    RBC_LOAD_SQLITE(column_int, "sqlite3_column_int");
    RBC_LOAD_SQLITE(column_int64, "sqlite3_column_int64");
    RBC_LOAD_SQLITE(column_blob, "sqlite3_column_blob");
    RBC_LOAD_SQLITE(column_bytes, "sqlite3_column_bytes");
    RBC_LOAD_SQLITE(finalize, "sqlite3_finalize");
    RBC_LOAD_SQLITE(busy_timeout, "sqlite3_busy_timeout");
#undef RBC_LOAD_SQLITE
    return RBC_NATIVE_OK;
}

typedef struct {
    rbc_sql_api sql;
    rbc_zlib_api zlib;
    sqlite3 *database;
    uint8_t *metadata;
    size_t metadata_length;
    size_t cell_count, input_count, output_valid;
    size_t owner_count, unit_cells, recurrent_edges, input_edges;
    int32_t *thresholds;
    size_t *recurrent_offsets;
    uint32_t *recurrent_sources;
    int32_t *recurrent_weights;
    size_t *input_offsets;
    uint32_t *input_sources;
    int32_t *input_weights;
    size_t *reverse_offsets;
    uint32_t *reverse_targets;
} rbc_graph_artifact;

static int rbc_json_size(const char *json, const char *key, size_t *value) {
    char needle[96];
    int written = snprintf(needle, sizeof(needle), "\"%s\":", key);
    if (written < 0 || (size_t)written >= sizeof(needle)) return 0;
    const char *cursor = strstr(json, needle);
    if (!cursor) return 0;
    cursor += (size_t)written;
    if (*cursor < '0' || *cursor > '9') return 0;
    uint64_t parsed = 0;
    while (*cursor >= '0' && *cursor <= '9') {
        unsigned digit = (unsigned)(*cursor - '0');
        if (parsed > (UINT64_MAX - digit) / 10u) return 0;
        parsed = parsed * 10u + digit;
        ++cursor;
    }
    if (parsed > SIZE_MAX) return 0;
    *value = (size_t)parsed;
    return 1;
}

static void rbc_graph_artifact_release(rbc_graph_artifact *artifact) {
    if (!artifact) return;
    free(artifact->metadata);
    free(artifact->thresholds);
    free(artifact->recurrent_offsets);
    free(artifact->recurrent_sources);
    free(artifact->recurrent_weights);
    free(artifact->input_offsets);
    free(artifact->input_sources);
    free(artifact->input_weights);
    free(artifact->reverse_offsets);
    free(artifact->reverse_targets);
    if (artifact->database) artifact->sql.close(artifact->database);
    if (artifact->zlib.library) dlclose(artifact->zlib.library);
    if (artifact->sql.library) dlclose(artifact->sql.library);
    free(artifact);
}

int rbc_graph_artifact_open(const char *database_path, const char *artifact_id,
                            void **artifact_out) {
    if (!database_path || !artifact_id || !artifact_out)
        return RBC_NATIVE_NULL_POINTER;
    *artifact_out = NULL;
    if (sizeof(size_t) != 8 || sizeof(int32_t) != 4 || sizeof(uint32_t) != 4)
        return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
    rbc_graph_artifact *artifact = (rbc_graph_artifact *)calloc(1, sizeof(*artifact));
    if (!artifact) return RBC_NATIVE_ALLOCATION_FAILURE;
    int status = rbc_load_sqlite_api(&artifact->sql);
    if (status != RBC_NATIVE_OK) {
        rbc_graph_artifact_release(artifact);
        return status;
    }
    int rc = artifact->sql.open_v2(database_path, &artifact->database,
        RBC_SQLITE_OPEN_READONLY | RBC_SQLITE_OPEN_FULLMUTEX, NULL);
    if (rc != RBC_SQLITE_OK) {
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_STORAGE_ERROR;
    }
    const char *query =
        "SELECT format_version,metadata,thresholds,recurrent_offsets,"
        "recurrent_sources,recurrent_weights,input_offsets,input_sources,"
        "input_weights,reverse_offsets,reverse_targets,sha256 "
        "FROM rbc_graph_artifact WHERE artifact_id=?1";
    sqlite3_stmt *statement = NULL;
    if (artifact->sql.prepare_v2(artifact->database, query, -1,
                                 &statement, NULL) != RBC_SQLITE_OK ||
        artifact->sql.bind_text(statement, 1, artifact_id, -1,
                                RBC_SQLITE_TRANSIENT) != RBC_SQLITE_OK) {
        if (statement) artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
    }
    int row_status = artifact->sql.step(statement);
    if (row_status == RBC_SQLITE_DONE) {
        artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_GRAPH_ARTIFACT_MISSING;
    }
    if (row_status != RBC_SQLITE_ROW) {
        artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
    }
    int artifact_version = artifact->sql.column_int(statement, 0);
    if (artifact_version < 1 || artifact_version > 3) {
        artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
    }
    int metadata_bytes = artifact->sql.column_bytes(statement, 1);
    const uint8_t *metadata_blob = (const uint8_t *)artifact->sql.column_blob(statement, 1);
    if (metadata_bytes <= 0 || !metadata_blob) {
        artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
    }
    static const uint8_t compressed_magic[6] = {'R', 'B', 'C', 'G', 'Z', '1'};
    int metadata_compressed = metadata_bytes >= 14 &&
        memcmp(metadata_blob, compressed_magic, sizeof(compressed_magic)) == 0;
    size_t raw_metadata_bytes = (size_t)metadata_bytes;
    if (metadata_compressed) {
        if (artifact_version < 3 || (size_t)metadata_bytes <= 14u ||
            (artifact->zlib.library == NULL &&
             !rbc_load_zlib_api(&artifact->zlib))) {
            artifact->sql.finalize(statement);
            rbc_graph_artifact_release(artifact);
            return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
        }
        uint64_t decoded_size = 0;
        for (size_t byte = 0; byte < 8; ++byte)
            decoded_size = (decoded_size << 8) | metadata_blob[6 + byte];
        if (decoded_size > SIZE_MAX - 1u ||
            (size_t)(unsigned long)decoded_size != (size_t)decoded_size) {
            artifact->sql.finalize(statement);
            rbc_graph_artifact_release(artifact);
            return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
        }
        raw_metadata_bytes = (size_t)decoded_size;
    }
    artifact->metadata = (uint8_t *)malloc(raw_metadata_bytes + 1u);
    if (!artifact->metadata) {
        artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    if (metadata_compressed) {
        unsigned long decoded_size = (unsigned long)raw_metadata_bytes;
        int zstatus = artifact->zlib.uncompress(
            artifact->metadata, &decoded_size, metadata_blob + 14,
            (unsigned long)((size_t)metadata_bytes - 14u));
        if (zstatus != 0 || decoded_size != (unsigned long)raw_metadata_bytes) {
            artifact->sql.finalize(statement);
            rbc_graph_artifact_release(artifact);
            return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
        }
    } else {
        memcpy(artifact->metadata, metadata_blob, raw_metadata_bytes);
    }
    artifact->metadata[raw_metadata_bytes] = 0;
    artifact->metadata_length = raw_metadata_bytes;
    const char *json = (const char *)artifact->metadata;
    size_t format_version = 0;
    if (!rbc_json_size(json, "format_version", &format_version) ||
        format_version != (size_t)artifact_version ||
        !rbc_json_size(json, "cell_count", &artifact->cell_count) ||
        !rbc_json_size(json, "input_count", &artifact->input_count) ||
        !rbc_json_size(json, "output_valid", &artifact->output_valid) ||
        !rbc_json_size(json, "owner_count", &artifact->owner_count) ||
        !rbc_json_size(json, "unit_cells", &artifact->unit_cells) ||
        !rbc_json_size(json, "recurrent_edges", &artifact->recurrent_edges) ||
        !rbc_json_size(json, "input_edges", &artifact->input_edges) ||
        !artifact->cell_count || !artifact->input_count ||
        !strstr(json, "\"byte_order\":\"little\"") ||
        artifact->output_valid >= artifact->cell_count ||
        artifact->cell_count > SIZE_MAX / sizeof(int32_t) - 1u ||
        artifact->recurrent_edges > SIZE_MAX / sizeof(uint32_t) ||
        artifact->input_edges > SIZE_MAX / sizeof(uint32_t)) {
        artifact->sql.finalize(statement);
        rbc_graph_artifact_release(artifact);
        return RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
    }

    const size_t expected_bytes[9] = {
        artifact->cell_count * sizeof(int32_t),
        (artifact->cell_count + 1u) * sizeof(size_t),
        artifact->recurrent_edges * sizeof(uint32_t),
        artifact->recurrent_edges * sizeof(int32_t),
        (artifact->cell_count + 1u) * sizeof(size_t),
        artifact->input_edges * sizeof(uint32_t),
        artifact->input_edges * sizeof(int32_t),
        (artifact->cell_count + 1u) * sizeof(size_t),
        artifact->recurrent_edges * sizeof(uint32_t)
    };
    const int columns[9] = {2,3,4,5,6,7,8,9,10};
    void *destinations[9] = {
        NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL
    };
    uint8_t **dest[9] = {
        (uint8_t **)&artifact->thresholds,
        (uint8_t **)&artifact->recurrent_offsets,
        (uint8_t **)&artifact->recurrent_sources,
        (uint8_t **)&artifact->recurrent_weights,
        (uint8_t **)&artifact->input_offsets,
        (uint8_t **)&artifact->input_sources,
        (uint8_t **)&artifact->input_weights,
        (uint8_t **)&artifact->reverse_offsets,
        (uint8_t **)&artifact->reverse_targets
    };
    rbc_sha256_context digest;
    rbc_sha256_init(&digest);
    rbc_sha256_update(&digest, metadata_blob, (size_t)metadata_bytes);
    for (size_t index = 0; index < 9; ++index) {
        int bytes = artifact->sql.column_bytes(statement, columns[index]);
        const void *blob = artifact->sql.column_blob(statement, columns[index]);
        size_t expected = expected_bytes[index];
        if (index == 7 || index == 8) {
            if (bytes == 0 && !blob) expected = 0;
            else if (bytes <= 0 || !blob) {
                status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
                goto artifact_fail;
            }
        } else if (bytes < 0 || (expected && !blob)) {
            status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
            goto artifact_fail;
        }
        int compressed = bytes >= 14 && blob &&
            memcmp(blob, compressed_magic, sizeof(compressed_magic)) == 0;
        if (compressed) {
            if (artifact_version < 2 || (size_t)bytes <= 14u ||
                (artifact->zlib.library == NULL &&
                 !rbc_load_zlib_api(&artifact->zlib))) {
                status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
                goto artifact_fail;
            }
            const uint8_t *encoded = (const uint8_t *)blob;
            uint64_t decoded_size = 0;
            for (size_t byte = 0; byte < 8; ++byte)
                decoded_size = (decoded_size << 8) | encoded[6 + byte];
            if (decoded_size != (uint64_t)expected ||
                (size_t)(unsigned long)expected != expected) {
                status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
                goto artifact_fail;
            }
        } else if (bytes < 0 || (size_t)bytes != expected) {
            status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
            goto artifact_fail;
        }
        if (expected) {
            destinations[index] = malloc(expected);
            if (!destinations[index]) {
                status = RBC_NATIVE_ALLOCATION_FAILURE;
                goto artifact_fail;
            }
            if (compressed) {
                const uint8_t *encoded = (const uint8_t *)blob;
                unsigned long decoded_size = (unsigned long)expected;
                int zstatus = artifact->zlib.uncompress(
                    (unsigned char *)destinations[index], &decoded_size,
                    encoded + 14, (unsigned long)((size_t)bytes - 14u));
                if (zstatus != 0 || decoded_size != (unsigned long)expected) {
                    status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
                    goto artifact_fail;
                }
            } else {
                memcpy(destinations[index], blob, expected);
            }
            *dest[index] = (uint8_t *)destinations[index];
        }
        if (bytes > 0)
            rbc_sha256_update(&digest, (const uint8_t *)blob, (size_t)bytes);
    }
    {
        uint8_t actual[32];
        const uint8_t *stored = (const uint8_t *)artifact->sql.column_blob(statement, 11);
        int stored_bytes = artifact->sql.column_bytes(statement, 11);
        rbc_sha256_final(&digest, actual);
        if (stored_bytes != 32 || !stored || memcmp(actual, stored, 32) != 0) {
            status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
            goto artifact_fail;
        }
    }
    artifact->sql.finalize(statement);
    statement = NULL;
    if (artifact->recurrent_offsets[0] != 0 ||
        artifact->recurrent_offsets[artifact->cell_count] != artifact->recurrent_edges ||
        artifact->input_offsets[0] != 0 ||
        artifact->input_offsets[artifact->cell_count] != artifact->input_edges ||
        !artifact->reverse_offsets || !artifact->reverse_targets ||
        artifact->reverse_offsets[0] != 0 ||
        artifact->reverse_offsets[artifact->cell_count] != artifact->recurrent_edges) {
        status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
        goto artifact_fail;
    }
    for (size_t cell = 0; cell < artifact->cell_count; ++cell) {
        if (artifact->recurrent_offsets[cell] > artifact->recurrent_offsets[cell + 1] ||
            artifact->input_offsets[cell] > artifact->input_offsets[cell + 1] ||
            artifact->reverse_offsets[cell] > artifact->reverse_offsets[cell + 1]) {
            status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
            goto artifact_fail;
        }
    }
    for (size_t edge = 0; edge < artifact->recurrent_edges; ++edge) {
        if (artifact->recurrent_sources[edge] >= artifact->cell_count ||
            artifact->reverse_targets[edge] >= artifact->cell_count) {
            status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
            goto artifact_fail;
        }
    }
    for (size_t edge = 0; edge < artifact->input_edges; ++edge) {
        if (artifact->input_sources[edge] >= artifact->input_count) {
            status = RBC_NATIVE_GRAPH_ARTIFACT_ERROR;
            goto artifact_fail;
        }
    }
    *artifact_out = artifact;
    return RBC_NATIVE_OK;

artifact_fail:
    if (statement) artifact->sql.finalize(statement);
    rbc_graph_artifact_release(artifact);
    return status;
}

void rbc_graph_artifact_close(void *handle) {
    rbc_graph_artifact_release((rbc_graph_artifact *)handle);
}

const uint8_t *rbc_graph_artifact_metadata(void *handle, size_t *length) {
    rbc_graph_artifact *a = (rbc_graph_artifact *)handle;
    if (!a || !length) return NULL;
    *length = a->metadata_length;
    return a->metadata;
}
#define RBC_GRAPH_GETTER(name, field, type) \
    type name(void *handle) { \
        rbc_graph_artifact *a = (rbc_graph_artifact *)handle; \
        return a ? a->field : (type)0; \
    }
RBC_GRAPH_GETTER(rbc_graph_artifact_cell_count, cell_count, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_input_count, input_count, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_output_valid, output_valid, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_owner_count, owner_count, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_unit_cells, unit_cells, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_recurrent_edges, recurrent_edges, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_input_edges, input_edges, size_t)
RBC_GRAPH_GETTER(rbc_graph_artifact_thresholds, thresholds, const int32_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_recurrent_offsets, recurrent_offsets, const size_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_recurrent_sources, recurrent_sources, const uint32_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_recurrent_weights, recurrent_weights, const int32_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_input_offsets, input_offsets, const size_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_input_sources, input_sources, const uint32_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_input_weights, input_weights, const int32_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_reverse_offsets, reverse_offsets, const size_t *)
RBC_GRAPH_GETTER(rbc_graph_artifact_reverse_targets, reverse_targets, const uint32_t *)
#undef RBC_GRAPH_GETTER

static void rbc_close_state_transaction(rbc_state_transaction *transaction,
                                        int commit) {
    if (!transaction) return;
    if (transaction->database) {
        if (commit > 0)
            (void)transaction->sql.exec(transaction->database, "COMMIT", NULL,
                                        NULL, NULL);
        else if (commit == 0)
            (void)transaction->sql.exec(transaction->database, "ROLLBACK", NULL,
                                        NULL, NULL);
        (void)transaction->sql.close(transaction->database);
    }
    if (transaction->sql.library) (void)dlclose(transaction->sql.library);
    if (transaction->zlib.library) (void)dlclose(transaction->zlib.library);
    free(transaction);
}

int rbc_state_txn_open(const char *database_path, void **transaction_out) {
    if (!database_path || !transaction_out) return RBC_NATIVE_NULL_POINTER;
    *transaction_out = NULL;
    rbc_state_transaction *transaction = (rbc_state_transaction *)calloc(
        1, sizeof(*transaction));
    if (!transaction) return RBC_NATIVE_ALLOCATION_FAILURE;
    int status = rbc_load_sqlite_api(&transaction->sql);
    if (status != RBC_NATIVE_OK) {
        if (transaction->sql.library) dlclose(transaction->sql.library);
        free(transaction);
        return status;
    }
    (void)rbc_load_zlib_api(&transaction->zlib);
    int result = transaction->sql.open_v2(
        database_path, &transaction->database,
        RBC_SQLITE_OPEN_READWRITE | RBC_SQLITE_OPEN_CREATE |
            RBC_SQLITE_OPEN_FULLMUTEX,
        NULL);
    if (result != RBC_SQLITE_OK || !transaction->database ||
        transaction->sql.busy_timeout(transaction->database, 30000) != RBC_SQLITE_OK ||
        transaction->sql.exec(transaction->database, "PRAGMA foreign_keys=ON",
                              NULL, NULL, NULL) != RBC_SQLITE_OK ||
        transaction->sql.exec(
            transaction->database,
            "CREATE TABLE IF NOT EXISTS recurrent_state ("
            "slot INTEGER PRIMARY KEY, owner_count INTEGER NOT NULL, "
            "cell_count INTEGER NOT NULL, state BLOB NOT NULL, digest BLOB NOT NULL)",
            NULL, NULL, NULL) != RBC_SQLITE_OK ||
        transaction->sql.exec(transaction->database, "BEGIN IMMEDIATE",
                              NULL, NULL, NULL) != RBC_SQLITE_OK) {
        rbc_close_state_transaction(transaction, 0);
        return RBC_NATIVE_STORAGE_ERROR;
    }
    *transaction_out = transaction;
    return RBC_NATIVE_OK;
}

int rbc_state_txn_load(
    void *handle, int slot, uint8_t *state, size_t state_capacity,
    size_t *state_length, size_t *owner_count, size_t *cell_count,
    int *exists
) {
    if (!handle || !state_length || !owner_count || !cell_count || !exists ||
        (state_capacity && !state))
        return RBC_NATIVE_NULL_POINTER;
    rbc_state_transaction *transaction = (rbc_state_transaction *)handle;
    sqlite3_stmt *statement = NULL;
    const char *sql = "SELECT owner_count,cell_count,state,digest "
                      "FROM recurrent_state WHERE slot=?";
    if (transaction->sql.prepare_v2(transaction->database, sql, -1,
                                    &statement, NULL) != RBC_SQLITE_OK ||
        !statement || transaction->sql.bind_int(statement, 1, slot) != RBC_SQLITE_OK) {
        if (statement) transaction->sql.finalize(statement);
        return RBC_NATIVE_STORAGE_ERROR;
    }
    int result = transaction->sql.step(statement);
    if (result == RBC_SQLITE_DONE) {
        *exists = 0;
        *state_length = *owner_count = *cell_count = 0;
        transaction->sql.finalize(statement);
        return RBC_NATIVE_OK;
    }
    if (result != RBC_SQLITE_ROW) {
        transaction->sql.finalize(statement);
        return RBC_NATIVE_STORAGE_ERROR;
    }
    int owner_value = transaction->sql.column_int(statement, 0);
    int64_t cells_value = transaction->sql.column_int64(statement, 1);
    int payload_bytes = transaction->sql.column_bytes(statement, 2);
    int digest_bytes = transaction->sql.column_bytes(statement, 3);
    const void *payload = transaction->sql.column_blob(statement, 2);
    const void *stored_digest = transaction->sql.column_blob(statement, 3);
    if (owner_value < 0 || cells_value < 0 || payload_bytes < 0 ||
        digest_bytes < 0 || (size_t)payload_bytes > state_capacity ||
        (uint64_t)cells_value > state_capacity ||
        (payload_bytes && !payload) || (digest_bytes && !stored_digest)) {
        transaction->sql.finalize(statement);
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    size_t raw_length = (size_t)cells_value;
    static const uint8_t compressed_magic[5] = {'R', 'B', 'C', 'Z', '1'};
    int compressed = payload_bytes >= (int)sizeof(compressed_magic) &&
        memcmp(payload, compressed_magic, sizeof(compressed_magic)) == 0;
    if (compressed) {
        if (!transaction->zlib.uncompress ||
            payload_bytes == (int)sizeof(compressed_magic)) {
            transaction->sql.finalize(statement);
            return RBC_NATIVE_STATE_INTEGRITY_ERROR;
        }
        unsigned long decoded_length = (unsigned long)state_capacity;
        int zstatus = transaction->zlib.uncompress(
            state, &decoded_length,
            (const unsigned char *)payload + sizeof(compressed_magic),
            (unsigned long)(payload_bytes - (int)sizeof(compressed_magic)));
        if (zstatus != 0 || decoded_length != (unsigned long)raw_length) {
            transaction->sql.finalize(statement);
            return RBC_NATIVE_STATE_INTEGRITY_ERROR;
        }
    } else {
        if ((size_t)payload_bytes != raw_length) {
            transaction->sql.finalize(statement);
            return RBC_NATIVE_STATE_INTEGRITY_ERROR;
        }
        if (payload_bytes) memcpy(state, payload, (size_t)payload_bytes);
    }
    if (digest_bytes != 32) {
        transaction->sql.finalize(statement);
        return RBC_NATIVE_STATE_INTEGRITY_ERROR;
    }
    uint8_t calculated_digest[32];
    rbc_sha256(state, raw_length, calculated_digest);
    if (memcmp(stored_digest, calculated_digest, 32) != 0) {
        transaction->sql.finalize(statement);
        return RBC_NATIVE_STATE_INTEGRITY_ERROR;
    }
    for (size_t index = 0; index < raw_length; ++index) {
        if (state[index] > 1) {
            transaction->sql.finalize(statement);
            return RBC_NATIVE_NON_BINARY_STATE;
        }
    }
    *exists = 1;
    *state_length = raw_length;
    *owner_count = (size_t)owner_value;
    *cell_count = (size_t)cells_value;
    transaction->sql.finalize(statement);
    return RBC_NATIVE_OK;
}

int rbc_state_txn_save(
    void *handle, int slot, size_t owner_count, size_t cell_count,
    const uint8_t *state, size_t state_length
) {
    if (!handle || !state) return RBC_NATIVE_NULL_POINTER;
    if (owner_count > INT32_MAX || cell_count > INT64_MAX ||
        state_length > INT32_MAX || state_length != cell_count)
        return RBC_NATIVE_SIZE_OVERFLOW;
    for (size_t index = 0; index < state_length; ++index)
        if (state[index] > 1) return RBC_NATIVE_NON_BINARY_STATE;
    uint8_t digest[32];
    rbc_sha256(state, state_length, digest);
    rbc_state_transaction *transaction = (rbc_state_transaction *)handle;
    const uint8_t *stored_state = state;
    size_t stored_length = state_length;
    uint8_t *compressed_state = NULL;
    static const uint8_t compressed_magic[5] = {'R', 'B', 'C', 'Z', '1'};
    /* Small snapshots do not repay compression overhead. Large recurrent
     * states are compressed only when the result (including its format tag)
     * is strictly smaller; incompressible states remain byte-for-byte raw. */
    if (state_length >= (size_t)(1u << 20) &&
        transaction->zlib.compress_bound && transaction->zlib.compress2) {
        unsigned long bound = transaction->zlib.compress_bound(
            (unsigned long)state_length);
        if (bound <= (unsigned long)(INT32_MAX - sizeof(compressed_magic))) {
            compressed_state = (uint8_t *)malloc(
                (size_t)bound + sizeof(compressed_magic));
            if (compressed_state) {
                unsigned long encoded_length = bound;
                int zstatus = transaction->zlib.compress2(
                    compressed_state + sizeof(compressed_magic),
                    &encoded_length, state, (unsigned long)state_length, 1);
                if (zstatus == 0 &&
                    encoded_length + sizeof(compressed_magic) < state_length) {
                    memcpy(compressed_state, compressed_magic,
                           sizeof(compressed_magic));
                    stored_state = compressed_state;
                    stored_length = (size_t)encoded_length +
                        sizeof(compressed_magic);
                } else {
                    free(compressed_state);
                    compressed_state = NULL;
                }
            }
        }
    }
    sqlite3_stmt *statement = NULL;
    const char *sql =
        "INSERT INTO recurrent_state VALUES(?,?,?,?,?) "
        "ON CONFLICT(slot) DO UPDATE SET owner_count=excluded.owner_count, "
        "cell_count=excluded.cell_count,state=excluded.state,digest=excluded.digest";
    int result = transaction->sql.prepare_v2(transaction->database, sql, -1,
                                             &statement, NULL);
    if (result != RBC_SQLITE_OK || !statement ||
        transaction->sql.bind_int(statement, 1, slot) != RBC_SQLITE_OK ||
        transaction->sql.bind_int64(statement, 2, (int64_t)owner_count) != RBC_SQLITE_OK ||
        transaction->sql.bind_int64(statement, 3, (int64_t)cell_count) != RBC_SQLITE_OK ||
        transaction->sql.bind_blob(statement, 4, stored_state,
                                   (int)stored_length,
                                   RBC_SQLITE_TRANSIENT) != RBC_SQLITE_OK ||
        transaction->sql.bind_blob(statement, 5, digest, (int)sizeof(digest),
                                   RBC_SQLITE_TRANSIENT) != RBC_SQLITE_OK ||
        transaction->sql.step(statement) != RBC_SQLITE_DONE) {
        if (statement) transaction->sql.finalize(statement);
        free(compressed_state);
        return RBC_NATIVE_STORAGE_ERROR;
    }
    transaction->sql.finalize(statement);
    free(compressed_state);
    return RBC_NATIVE_OK;
}

int rbc_state_txn_commit(void *handle) {
    if (!handle) return RBC_NATIVE_NULL_POINTER;
    rbc_state_transaction *transaction = (rbc_state_transaction *)handle;
    int status = transaction->sql.exec(transaction->database, "COMMIT", NULL,
                                       NULL, NULL) == RBC_SQLITE_OK
        ? RBC_NATIVE_OK : RBC_NATIVE_STORAGE_ERROR;
    if (status != RBC_NATIVE_OK)
        (void)transaction->sql.exec(transaction->database, "ROLLBACK", NULL,
                                    NULL, NULL);
    rbc_close_state_transaction(transaction, -1);
    return status;
}

void rbc_state_txn_rollback(void *handle) {
    rbc_close_state_transaction((rbc_state_transaction *)handle, 0);
}

/*
 * Exact synchronous RBC threshold-network step.
 *
 * The executor applies the declared cell equations. It does not parse
 * commands, select memories, or choose response content. Its recurrent-response
 * ABI may follow a recurrent transport-mode cell to perform the matching
 * readout; this is boundary execution, not command interpretation.
 * Edges are target-major CSR so large sparse recurrent networks avoid a dense
 * N x N weight matrix. Inputs and state are read-only for the whole tick;
 * next_state is written separately to preserve synchronous semantics.
 *
 * Return codes: 0 success, 1 null pointer, 2 invalid binary state/input,
 * 3 out-of-range source index.
 */
uint32_t rbc_native_executor_abi_version(void) {
    return RBC_NATIVE_EXECUTOR_ABI_VERSION;
}

static int rbc_validate_sparse_graph(
    size_t cell_count,
    size_t input_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets,
    const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets,
    const uint32_t *input_sources,
    const int32_t *input_weights
) {
    if (!cell_count || !thresholds || !recurrent_offsets || !input_offsets) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (recurrent_offsets[0] != 0 || input_offsets[0] != 0) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t target = 0; target < cell_count; ++target) {
        if (recurrent_offsets[target] > recurrent_offsets[target + 1] ||
            input_offsets[target] > input_offsets[target + 1]) {
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
    }
    if ((recurrent_offsets[cell_count] &&
         (!recurrent_sources || !recurrent_weights)) ||
        (input_offsets[cell_count] && (!input_sources || !input_weights))) {
        return RBC_NATIVE_NULL_POINTER;
    }
    for (size_t edge = 0; edge < recurrent_offsets[cell_count]; ++edge) {
        if ((size_t)recurrent_sources[edge] >= cell_count) {
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
    }
    for (size_t edge = 0; edge < input_offsets[cell_count]; ++edge) {
        if ((size_t)input_sources[edge] >= input_count) {
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
    }
    return RBC_NATIVE_OK;
}

/* Bounded diagnostic probe.  It records selected native cell states after a
 * tick; it does not participate in threshold evaluation or bot decisions. */
static const uint32_t *rbc_debug_trace_cells = NULL;
static size_t rbc_debug_trace_cell_count = 0;
static uint8_t *rbc_debug_trace_buffer = NULL;
static size_t rbc_debug_trace_capacity = 0;
static size_t rbc_debug_trace_length = 0;

void rbc_debug_trace_configure(const uint32_t *cells, size_t cell_count,
                               uint8_t *buffer, size_t tick_capacity) {
    rbc_debug_trace_cells = cells;
    rbc_debug_trace_cell_count = cell_count;
    rbc_debug_trace_buffer = buffer;
    rbc_debug_trace_capacity = tick_capacity;
    rbc_debug_trace_length = 0;
}

size_t rbc_debug_trace_count(void) {
    return rbc_debug_trace_length;
}

void rbc_debug_trace_disable(void) {
    rbc_debug_trace_cells = NULL;
    rbc_debug_trace_cell_count = 0;
    rbc_debug_trace_buffer = NULL;
    rbc_debug_trace_capacity = 0;
    rbc_debug_trace_length = 0;
}

static void rbc_debug_trace_record(size_t cell_count,
                                   const uint8_t *next_state) {
    if (!rbc_debug_trace_cells || !rbc_debug_trace_buffer ||
        !rbc_debug_trace_cell_count ||
        rbc_debug_trace_length >= rbc_debug_trace_capacity) return;
    uint8_t *row = rbc_debug_trace_buffer +
        rbc_debug_trace_length * rbc_debug_trace_cell_count;
    for (size_t index = 0; index < rbc_debug_trace_cell_count; ++index) {
        uint32_t cell = rbc_debug_trace_cells[index];
        row[index] = (size_t)cell < cell_count ? next_state[cell] : 0;
    }
    ++rbc_debug_trace_length;
}

static rbc_sparse_tick_hook rbc_tick_hook = NULL;
static void *rbc_tick_hook_user_data = NULL;

int rbc_native_set_tick_hook(rbc_sparse_tick_hook hook, void *user_data) {
    rbc_tick_hook = hook;
    rbc_tick_hook_user_data = user_data;
    return RBC_NATIVE_OK;
}

static void rbc_compute_sparse_tick_reference(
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
) {
    (void)input_count;
#ifdef _OPENMP
#pragma omp parallel for schedule(static) if(cell_count >= 16384)
#endif
    for (size_t target = 0; target < cell_count; ++target) {
        int64_t score = 0;
        for (size_t edge = recurrent_offsets[target];
             edge < recurrent_offsets[target + 1]; ++edge) {
            uint32_t source = recurrent_sources[edge];
            score += (int64_t)recurrent_weights[edge] * state[source];
        }
        for (size_t edge = input_offsets[target];
             edge < input_offsets[target + 1]; ++edge) {
            uint32_t source = input_sources[edge];
            score += (int64_t)input_weights[edge] * inputs[source];
        }
        next_state[target] = (uint8_t)(score > thresholds[target]);
    }
    rbc_debug_trace_record(cell_count, next_state);
}

static void rbc_compute_sparse_tick(
    size_t cell_count, size_t input_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const uint8_t *state, const uint8_t *inputs, uint8_t *next_state) {
    if (rbc_tick_hook && rbc_tick_hook(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, state, inputs, next_state,
            rbc_tick_hook_user_data) == RBC_NATIVE_OK) {
        rbc_debug_trace_record(cell_count, next_state);
        return;
    }
    rbc_compute_sparse_tick_reference(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights, state, inputs, next_state);
}

static int rbc_validate_binary_inputs(size_t count, const uint8_t *values) {
    for (size_t index = 0; index < count; ++index) {
        if (values[index] > 1) return RBC_NATIVE_NON_BINARY_INPUT;
    }
    return RBC_NATIVE_OK;
}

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
) {
    if (!state || !next_state || (input_count && !inputs)) {
        return RBC_NATIVE_NULL_POINTER;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(input_count, inputs);
    if (status != RBC_NATIVE_OK) return status;
    rbc_compute_sparse_tick(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, state, inputs, next_state);
    return 0;
}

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
) {
    if (frame_count == 0) return 0;
    if (!cell_count || !initial_state || (input_count && !input_frames) ||
        !state_trace) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if ((input_count && frame_count > SIZE_MAX / input_count) ||
        frame_count > SIZE_MAX / cell_count) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(frame_count * input_count, input_frames);
    if (status != RBC_NATIVE_OK) return status;

    for (size_t frame = 0; frame < frame_count; ++frame) {
        const uint8_t *state = frame == 0
            ? initial_state
            : state_trace + (frame - 1) * cell_count;
        const uint8_t *inputs = input_count
            ? input_frames + frame * input_count
            : NULL;
        uint8_t *next_state = state_trace + frame * cell_count;
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, state, inputs, next_state);
    }
    return RBC_NATIVE_OK;
}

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
) {
    if (!thresholds || !recurrent_offsets || !recurrent_sources ||
        !recurrent_weights || !input_offsets || !input_sources ||
        !input_weights || !reverse_offsets || !reverse_targets ||
        !initial_state || !inputs || !final_state || !active_evaluations ||
        !mismatch_frame) return RBC_NATIVE_NULL_POINTER;
    if (cell_count == 0 || frame_count == 0) return RBC_NATIVE_SIZE_OVERFLOW;

    uint8_t *dense = (uint8_t *)malloc(cell_count);
    uint8_t *active = (uint8_t *)malloc(cell_count);
    uint8_t *dense_next = (uint8_t *)malloc(cell_count);
    uint8_t *active_next = (uint8_t *)malloc(cell_count);
    uint8_t *changed = (uint8_t *)malloc(cell_count);
    uint8_t *marked = (uint8_t *)malloc(cell_count);
    uint8_t *previous_inputs = (uint8_t *)calloc(input_count ? input_count : 1, 1);
    if (!dense || !active || !dense_next || !active_next || !changed ||
        !marked || !previous_inputs) {
        free(dense); free(active); free(dense_next); free(active_next);
        free(changed); free(marked); free(previous_inputs);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(dense, initial_state, cell_count);
    memcpy(active, initial_state, cell_count);
    memset(changed, 1, cell_count);
    *active_evaluations = 0;
    *mismatch_frame = SIZE_MAX;

    for (size_t frame = 0; frame < frame_count; ++frame) {
        const uint8_t *frame_inputs = inputs + frame * input_count;
        memset(marked, 0, cell_count);
        if (frame == 0) {
            memset(marked, 1, cell_count);
        } else {
            for (size_t source = 0; source < cell_count; ++source) {
                if (!changed[source]) continue;
                for (size_t edge = reverse_offsets[source];
                     edge < reverse_offsets[source + 1]; ++edge) {
                    uint32_t target = reverse_targets[edge];
                    if (target >= cell_count) {
                        free(dense); free(active); free(dense_next);
                        free(active_next); free(changed); free(marked);
                        free(previous_inputs);
                        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
                    }
                    marked[target] = 1;
                }
            }
            for (size_t target = 0; target < cell_count; ++target) {
                for (size_t edge = input_offsets[target];
                     edge < input_offsets[target + 1]; ++edge) {
                    uint32_t source = input_sources[edge];
                    if (source >= input_count) {
                        free(dense); free(active); free(dense_next);
                        free(active_next); free(changed); free(marked);
                        free(previous_inputs);
                        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
                    }
                    if (frame_inputs[source] != previous_inputs[source]) {
                        marked[target] = 1;
                        break;
                    }
                }
            }
        }

        for (size_t target = 0; target < cell_count; ++target) {
            int64_t dense_score = 0;
            int64_t active_score = 0;
            for (size_t edge = recurrent_offsets[target];
                 edge < recurrent_offsets[target + 1]; ++edge) {
                uint32_t source = recurrent_sources[edge];
                if (source >= cell_count) {
                    free(dense); free(active); free(dense_next);
                    free(active_next); free(changed); free(marked);
                    free(previous_inputs);
                    return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
                }
                dense_score += (int64_t)dense[source] * recurrent_weights[edge];
                if (marked[target]) {
                    active_score += (int64_t)active[source] * recurrent_weights[edge];
                }
            }
            for (size_t edge = input_offsets[target];
                 edge < input_offsets[target + 1]; ++edge) {
                dense_score += (int64_t)frame_inputs[input_sources[edge]] * input_weights[edge];
                if (marked[target]) {
                    active_score += (int64_t)frame_inputs[input_sources[edge]] * input_weights[edge];
                }
            }
            dense_next[target] = dense_score > thresholds[target] ? 1u : 0u;
            if (marked[target]) {
                (*active_evaluations)++;
                active_next[target] = active_score > thresholds[target] ? 1u : 0u;
            } else {
                active_next[target] = active[target];
            }
        }
        memcpy(changed, active, cell_count);
        for (size_t target = 0; target < cell_count; ++target) {
            changed[target] = active_next[target] != active[target];
            if (active_next[target] != dense_next[target]) {
                *mismatch_frame = frame;
                free(dense); free(active); free(dense_next);
                free(active_next); free(changed); free(marked);
                free(previous_inputs);
                return RBC_NATIVE_NO_OUTPUT;
            }
        }
        memcpy(dense, dense_next, cell_count);
        memcpy(active, active_next, cell_count);
        if (input_count) memcpy(previous_inputs, frame_inputs, input_count);
    }
    memcpy(final_state, active, cell_count);
    free(dense); free(active); free(dense_next); free(active_next);
    free(changed); free(marked); free(previous_inputs);
    return RBC_NATIVE_OK;
}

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
) {
    if (!frame_count) return RBC_NATIVE_OK;
    if (!cell_count || !initial_state || !final_state ||
        !evaluated_cells || !changed_cells || (input_count && !input_frames)) {
        return RBC_NATIVE_NULL_POINTER;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(frame_count * input_count, input_frames);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    if (!current || !next) {
        free(current); free(next); return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(current, initial_state, cell_count);
    uint64_t evaluated = 0;
    uint64_t changed = 0;
    for (size_t frame = 0; frame < frame_count; ++frame) {
        const uint8_t *inputs = input_count
            ? input_frames + frame * input_count : NULL;
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, current, inputs, next);
        evaluated += (uint64_t)cell_count;
        for (size_t cell = 0; cell < cell_count; ++cell)
            changed += (uint64_t)(current[cell] != next[cell]);
        uint8_t *swap = current; current = next; next = swap;
    }
    memcpy(final_state, current, cell_count);
    *evaluated_cells = evaluated;
    *changed_cells = changed;
    free(current); free(next);
    return RBC_NATIVE_OK;
}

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
) {
    if (!cell_count || !initial_state || !final_state ||
        (input_count && frame_count && !input_frames)) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (frame_count && ((input_count && frame_count > SIZE_MAX / input_count) ||
                        frame_count > SIZE_MAX / cell_count)) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    if (frame_count == 0) {
        for (size_t cell = 0; cell < cell_count; ++cell) {
            if (initial_state[cell] > 1) return RBC_NATIVE_NON_BINARY_INPUT;
        }
        memcpy(final_state, initial_state, cell_count);
        return RBC_NATIVE_OK;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(frame_count * input_count, input_frames);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    if (!current || !next) {
        free(current);
        free(next);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(current, initial_state, cell_count);
    for (size_t frame = 0; frame < frame_count; ++frame) {
        const uint8_t *inputs = input_count
            ? input_frames + frame * input_count
            : NULL;
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, current, inputs, next);
        uint8_t *swap = current;
        current = next;
        next = swap;
    }
    memcpy(final_state, current, cell_count);
    free(current);
    free(next);
    return status;
}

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
) {
    if (!cell_count || !input_count || !ascii_bit_inputs || !initial_state ||
        !final_state || (byte_count && !ascii_bytes))
        return RBC_NATIVE_NULL_POINTER;
    if (!maximum_command_bytes || byte_count > maximum_command_bytes)
        return RBC_NATIVE_STREAM_CAPACITY;
    if (reset_ticks > SIZE_MAX - byte_count ||
        reset_ticks + byte_count > SIZE_MAX - end_ticks ||
        reset_ticks + byte_count + end_ticks > SIZE_MAX - settle_ticks)
        return RBC_NATIVE_SIZE_OVERFLOW;
    size_t frame_count = reset_ticks + byte_count + end_ticks + settle_ticks;
    if (frame_count && frame_count > SIZE_MAX / input_count)
        return RBC_NATIVE_SIZE_OVERFLOW;
    size_t controls[] = {reset_input, end_input, char_valid_input,
                         stream_reset_input, stream_ascii_reset_input};
    for (size_t i = 0; i < sizeof(controls) / sizeof(controls[0]); ++i)
        if (controls[i] >= input_count) return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    for (size_t bit = 0; bit < 7; ++bit)
        if ((size_t)ascii_bit_inputs[bit] >= input_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    for (size_t i = 0; i < byte_count; ++i)
        if (ascii_bytes[i] > 0x7f) return RBC_NATIVE_NON_ASCII_INPUT;
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    if (!frame_count) {
        memcpy(final_state, initial_state, cell_count);
        return RBC_NATIVE_OK;
    }
    uint8_t *frames = (uint8_t *)calloc(frame_count * input_count, 1);
    if (!frames) return RBC_NATIVE_ALLOCATION_FAILURE;
    for (size_t tick = 0; tick < reset_ticks; ++tick) {
        uint8_t *frame = frames + tick * input_count;
        frame[reset_input] = 1;
        frame[char_valid_input] = 0;
        frame[stream_reset_input] = 1;
    }
    size_t data_base = reset_ticks;
    for (size_t offset = 0; offset < byte_count; ++offset) {
        uint8_t *frame = frames + (data_base + offset) * input_count;
        for (size_t bit = 0; bit < 7; ++bit)
            frame[ascii_bit_inputs[bit]] = (ascii_bytes[offset] >> bit) & 1u;
        frame[char_valid_input] = 1;
        if (offset == 0) frame[stream_ascii_reset_input] = 1;
    }
    size_t end_base = data_base + byte_count;
    for (size_t tick = 0; tick < end_ticks; ++tick) {
        uint8_t *frame = frames + (end_base + tick) * input_count;
        frame[ascii_bit_inputs[5]] = 1; /* delimiter is ASCII space (0x20) */
        frame[end_input] = 1;
        frame[char_valid_input] = 1;
    }
    size_t settle_base = end_base + end_ticks;
    for (size_t tick = 0; tick < settle_ticks; ++tick) {
        uint8_t *frame = frames + (settle_base + tick) * input_count;
        frame[ascii_bit_inputs[5]] = 1;
        frame[char_valid_input] = 0;
    }
    status = rbc_sparse_run_final(
        cell_count, input_count, frame_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, initial_state, frames, final_state);
    free(frames);
    return status;
}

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
) {
    if (!initial_state || !final_state || !ticks_executed ||
        (input_count && !inputs)) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (!cell_count || done_cell >= cell_count) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    if (cell_count > SIZE_MAX / sizeof(uint32_t)) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(input_count, inputs);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    if (!current || !next) {
        free(current);
        free(next);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(current, initial_state, cell_count);
    size_t ticks = 0;
    while (!current[done_cell] && ticks < max_ticks) {
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, current, inputs, next);
        uint8_t *swap = current;
        current = next;
        next = swap;
        rbc_debug_trace_record(cell_count, current);
        ++ticks;
    }
    memcpy(final_state, current, cell_count);
    *ticks_executed = ticks;
    const int completed = current[done_cell] != 0;
    free(current);
    free(next);
    return completed ? RBC_NATIVE_OK : RBC_NATIVE_TICK_LIMIT;
}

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
) {
    if (!initial_state || !final_state || !ticks_executed ||
        (input_count && !inputs) || !reverse_offsets) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (!cell_count || done_cell >= cell_count) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    if (cell_count > SIZE_MAX / sizeof(uint32_t)) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    const size_t edge_count = recurrent_offsets[cell_count];
    if (reverse_offsets[0] != 0 || reverse_offsets[cell_count] != edge_count ||
        (edge_count && !reverse_targets)) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t source = 0; source < cell_count; ++source) {
        if (reverse_offsets[source] > reverse_offsets[source + 1]) {
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
    }
    for (size_t edge = 0; edge < edge_count; ++edge) {
        if ((size_t)reverse_targets[edge] >= cell_count) {
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
    }
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(input_count, inputs);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    uint8_t *active_flags = (uint8_t *)calloc(cell_count, sizeof(uint8_t));
    uint32_t *active_targets = (uint32_t *)malloc(cell_count * sizeof(uint32_t));
    uint32_t *changed_sources = (uint32_t *)malloc(cell_count * sizeof(uint32_t));
    if (!current || !next || !active_flags || !active_targets ||
        !changed_sources) {
        free(current);
        free(next);
        free(active_flags);
        free(active_targets);
        free(changed_sources);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(current, initial_state, cell_count);
    size_t ticks = 0;
    if (!current[done_cell] && max_ticks) {
        /* The first transition accounts for arbitrary initial states and the
         * constant external frame. Every later frame has identical inputs. */
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, current, inputs, next);
        uint8_t *swap = current;
        current = next;
        next = swap;
        ++ticks;

        size_t changed_count = 0;
        for (size_t cell = 0; cell < cell_count; ++cell) {
            if (current[cell] != next[cell]) {
                changed_sources[changed_count++] = (uint32_t)cell;
            }
        }

        while (!current[done_cell] && ticks < max_ticks) {
            if (!changed_count) {
                /* The state is a fixed point under this constant input. Its
                 * exact final state is known for every remaining tick. */
                ticks = max_ticks;
                break;
            }
            size_t active_count = 0;
            for (size_t changed = 0; changed < changed_count; ++changed) {
                uint32_t source = changed_sources[changed];
                for (size_t edge = reverse_offsets[source];
                     edge < reverse_offsets[source + 1]; ++edge) {
                    uint32_t target = reverse_targets[edge];
                    if (!active_flags[target]) {
                        active_flags[target] = 1;
                        active_targets[active_count++] = target;
                    }
                }
            }
            memcpy(next, current, cell_count);
#ifdef _OPENMP
#pragma omp parallel for schedule(static) if(active_count >= 16384)
#endif
            for (size_t index = 0; index < active_count; ++index) {
                uint32_t target = active_targets[index];
                int64_t score = 0;
                for (size_t edge = recurrent_offsets[target];
                     edge < recurrent_offsets[target + 1]; ++edge) {
                    uint32_t source = recurrent_sources[edge];
                    score += (int64_t)recurrent_weights[edge] * current[source];
                }
                for (size_t edge = input_offsets[target];
                     edge < input_offsets[target + 1]; ++edge) {
                    uint32_t source = input_sources[edge];
                    score += (int64_t)input_weights[edge] * inputs[source];
                }
                next[target] = (uint8_t)(score > thresholds[target]);
            }

            size_t next_changed_count = 0;
            for (size_t index = 0; index < active_count; ++index) {
                uint32_t target = active_targets[index];
                active_flags[target] = 0;
                if (current[target] != next[target]) {
                    changed_sources[next_changed_count++] = target;
                }
            }
            swap = current;
            current = next;
            next = swap;
            rbc_debug_trace_record(cell_count, current);
            changed_count = next_changed_count;
            ++ticks;
        }
    }
    memcpy(final_state, current, cell_count);
    *ticks_executed = ticks;
    const int completed = current[done_cell] != 0;
    free(current);
    free(next);
    free(active_flags);
    free(active_targets);
    free(changed_sources);
    return completed ? RBC_NATIVE_OK : RBC_NATIVE_TICK_LIMIT;
}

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
) {
    if (!cell_count || !signal_cells || !signal_count || !initial_state ||
        !final_state || !ticks_executed || (input_count && !inputs))
        return RBC_NATIVE_NULL_POINTER;
    for (size_t index = 0; index < signal_count; ++index)
        if ((size_t)signal_cells[index] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(input_count, inputs);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    if (!current || !next) {
        free(current); free(next);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(current, initial_state, cell_count);
    size_t ticks = 0;
    int reached = 0;
    while (ticks < max_ticks) {
        for (size_t index = 0; index < signal_count; ++index) {
            if (current[signal_cells[index]]) {
                reached = 1;
                break;
            }
        }
        if (reached) break;
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets, input_sources,
            input_weights, current, inputs, next);
        uint8_t *swap = current; current = next; next = swap;
        ++ticks;
    }
    memcpy(final_state, current, cell_count);
    *ticks_executed = ticks;
    free(current); free(next);
    return reached ? RBC_NATIVE_OK : RBC_NATIVE_TICK_LIMIT;
}

static void rbc_batch_event_transition(
    size_t cell_count, size_t input_count,
    const int32_t *thresholds,
    const size_t *recurrent_offsets, const uint32_t *recurrent_sources,
    const int32_t *recurrent_weights,
    const size_t *input_offsets, const uint32_t *input_sources,
    const int32_t *input_weights,
    const size_t *reverse_offsets, const uint32_t *reverse_targets,
    const size_t *input_reverse_offsets, const uint32_t *input_reverse_targets,
    const uint8_t *inputs, uint8_t *previous_inputs, int *has_previous_inputs,
    uint8_t **current, uint8_t **next,
    uint8_t *active_flags, uint32_t *active_targets,
    uint32_t *changed_sources, size_t *changed_count
) {
    if (!*has_previous_inputs) {
        rbc_compute_sparse_tick(
            cell_count, input_count, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets,
            input_sources, input_weights, *current, inputs, *next);
        *changed_count = 0;
        for (size_t cell = 0; cell < cell_count; ++cell) {
            if ((*current)[cell] != (*next)[cell])
                changed_sources[(*changed_count)++] = (uint32_t)cell;
        }
        uint8_t *swap = *current; *current = *next; *next = swap;
        if (input_count) memcpy(previous_inputs, inputs, input_count);
        *has_previous_inputs = 1;
        return;
    }

    size_t active_count = 0;
    for (size_t changed = 0; changed < *changed_count; ++changed) {
        uint32_t source = changed_sources[changed];
        for (size_t edge = reverse_offsets[source];
             edge < reverse_offsets[source + 1]; ++edge) {
            uint32_t target = reverse_targets[edge];
            if (!active_flags[target]) {
                active_flags[target] = 1;
                active_targets[active_count++] = target;
            }
        }
    }
    for (size_t input = 0; input < input_count; ++input) {
        if (inputs[input] == previous_inputs[input]) continue;
        for (size_t edge = input_reverse_offsets[input];
             edge < input_reverse_offsets[input + 1]; ++edge) {
            uint32_t target = input_reverse_targets[edge];
            if (!active_flags[target]) {
                active_flags[target] = 1;
                active_targets[active_count++] = target;
            }
        }
    }
    /* After the preceding swap, *next is the state from before that tick.
     * Every cell not listed in changed_sources is identical in both buffers.
     * Synchronize only the cells that actually changed instead of copying the
     * full state vector on every event-driven tick. This preserves the dense
     * synchronous transition while avoiding O(cell_count) memory traffic for
     * sparse recurrent activity. */
    for (size_t changed = 0; changed < *changed_count; ++changed) {
        uint32_t cell = changed_sources[changed];
        (*next)[cell] = (*current)[cell];
    }
#ifdef _OPENMP
#pragma omp parallel for schedule(static) if(active_count >= 16384)
#endif
    for (size_t index = 0; index < active_count; ++index) {
        uint32_t target = active_targets[index];
        int64_t score = 0;
        for (size_t edge = recurrent_offsets[target];
             edge < recurrent_offsets[target + 1]; ++edge)
            score += (int64_t)recurrent_weights[edge] *
                     (*current)[recurrent_sources[edge]];
        for (size_t edge = input_offsets[target];
             edge < input_offsets[target + 1]; ++edge)
            score += (int64_t)input_weights[edge] * inputs[input_sources[edge]];
        (*next)[target] = (uint8_t)(score > thresholds[target]);
    }
    *changed_count = 0;
    for (size_t index = 0; index < active_count; ++index) {
        uint32_t target = active_targets[index];
        active_flags[target] = 0;
        if ((*current)[target] != (*next)[target])
            changed_sources[(*changed_count)++] = target;
    }
    uint8_t *swap = *current; *current = *next; *next = swap;
    if (input_count) memcpy(previous_inputs, inputs, input_count);
    rbc_debug_trace_record(cell_count, *current);
}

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
) {
    if (!operation_count || !cell_count || !operation_frame_offsets ||
        !done_cells || !initial_state || !final_state || !operation_ticks ||
        !completed_operations || (input_count && !settle_inputs) ||
        (explicit_frame_count && input_count && !explicit_frames) ||
        (readout_count && (!readout_cells || !readout_values)) ||
        !reverse_offsets) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (cell_count > SIZE_MAX / sizeof(uint32_t) ||
        (input_count && explicit_frame_count > SIZE_MAX / input_count) ||
        (readout_count && operation_count > SIZE_MAX / readout_count)) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights);
    if (status != RBC_NATIVE_OK) return status;
    const size_t edge_count = recurrent_offsets[cell_count];
    if (reverse_offsets[0] != 0 || reverse_offsets[cell_count] != edge_count ||
        (edge_count && !reverse_targets)) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t source = 0; source < cell_count; ++source) {
        if (reverse_offsets[source] > reverse_offsets[source + 1])
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t edge = 0; edge < edge_count; ++edge) {
        if ((size_t)reverse_targets[edge] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    if (operation_frame_offsets[0] != 0 ||
        operation_frame_offsets[operation_count] != explicit_frame_count)
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    for (size_t op = 0; op < operation_count; ++op) {
        if (operation_frame_offsets[op] > operation_frame_offsets[op + 1] ||
            (size_t)done_cells[op] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t index = 0; index < readout_count; ++index) {
        if ((size_t)readout_cells[index] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(input_count, settle_inputs);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(explicit_frame_count * input_count,
                                        explicit_frames);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    uint8_t *active_flags = (uint8_t *)calloc(cell_count, 1);
    uint32_t *active_targets = (uint32_t *)malloc(cell_count * sizeof(uint32_t));
    uint32_t *changed_sources = (uint32_t *)malloc(cell_count * sizeof(uint32_t));
    size_t input_edge_count = input_offsets[cell_count];
    size_t *input_reverse_offsets = (size_t *)calloc(input_count + 1,
                                                      sizeof(size_t));
    uint32_t *input_reverse_targets = input_edge_count
        ? (uint32_t *)malloc(input_edge_count * sizeof(uint32_t)) : NULL;
    size_t *input_cursor = input_count
        ? (size_t *)calloc(input_count, sizeof(size_t)) : NULL;
    uint8_t *previous_inputs = input_count ? (uint8_t *)calloc(input_count, 1) : NULL;
    if (!current || !next || !active_flags || !active_targets || !changed_sources ||
        !input_reverse_offsets || (input_edge_count && !input_reverse_targets) ||
        (input_count && (!input_cursor || !previous_inputs))) {
        free(current); free(next); free(active_flags);
        free(active_targets); free(changed_sources);
        free(input_reverse_offsets); free(input_reverse_targets);
        free(input_cursor); free(previous_inputs);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    for (size_t edge = 0; edge < input_edge_count; ++edge)
        ++input_reverse_offsets[(size_t)input_sources[edge] + 1];
    for (size_t input = 0; input < input_count; ++input)
        input_reverse_offsets[input + 1] += input_reverse_offsets[input];
    if (input_count) memcpy(input_cursor, input_reverse_offsets,
                             input_count * sizeof(size_t));
    for (size_t target = 0; target < cell_count; ++target) {
        for (size_t edge = input_offsets[target]; edge < input_offsets[target + 1]; ++edge) {
            uint32_t source = input_sources[edge];
            input_reverse_targets[input_cursor[source]++] = (uint32_t)target;
        }
    }
    memcpy(current, initial_state, cell_count);
    *completed_operations = 0;
    if (operation_count > SIZE_MAX / sizeof(size_t)) {
        free(current); free(next); free(active_flags);
        free(active_targets); free(changed_sources);
        free(input_reverse_offsets); free(input_reverse_targets);
        free(input_cursor); free(previous_inputs);
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    memset(operation_ticks, 0, operation_count * sizeof(size_t));
    int has_previous_inputs = 0;
    size_t changed_count = 0;

    for (size_t op = 0; op < operation_count; ++op) {
        for (size_t frame = operation_frame_offsets[op];
             frame < operation_frame_offsets[op + 1]; ++frame) {
            const uint8_t *frame_inputs = input_count
                ? explicit_frames + frame * input_count : NULL;
            rbc_batch_event_transition(
                cell_count, input_count, thresholds, recurrent_offsets,
                recurrent_sources, recurrent_weights, input_offsets,
                input_sources, input_weights, reverse_offsets, reverse_targets,
                input_reverse_offsets, input_reverse_targets, frame_inputs,
                previous_inputs, &has_previous_inputs, &current, &next,
                active_flags, active_targets, changed_sources, &changed_count);
            ++operation_ticks[op];
        }

        size_t settle_ticks = 0;
        if (!current[done_cells[op]] && max_settle_ticks) {
            rbc_batch_event_transition(
                cell_count, input_count, thresholds, recurrent_offsets,
                recurrent_sources, recurrent_weights, input_offsets,
                input_sources, input_weights, reverse_offsets, reverse_targets,
                input_reverse_offsets, input_reverse_targets, settle_inputs,
                previous_inputs, &has_previous_inputs, &current, &next,
                active_flags, active_targets, changed_sources, &changed_count);
            ++settle_ticks;
            ++operation_ticks[op];
            while (!current[done_cells[op]] && settle_ticks < max_settle_ticks) {
                if (!changed_count) {
                    operation_ticks[op] += max_settle_ticks - settle_ticks;
                    settle_ticks = max_settle_ticks;
                    break;
                }
                rbc_batch_event_transition(
                    cell_count, input_count, thresholds, recurrent_offsets,
                    recurrent_sources, recurrent_weights, input_offsets,
                    input_sources, input_weights, reverse_offsets, reverse_targets,
                    input_reverse_offsets, input_reverse_targets, settle_inputs,
                    previous_inputs, &has_previous_inputs, &current, &next,
                    active_flags, active_targets, changed_sources, &changed_count);
                ++settle_ticks;
                ++operation_ticks[op];
            }
        }
        if (!current[done_cells[op]]) {
            memcpy(final_state, current, cell_count);
            free(current); free(next); free(active_flags);
            free(active_targets); free(changed_sources);
            free(input_reverse_offsets); free(input_reverse_targets);
            free(input_cursor); free(previous_inputs);
            return RBC_NATIVE_TICK_LIMIT;
        }
        for (size_t bit = 0; bit < readout_count; ++bit)
            readout_values[op * readout_count + bit] = current[readout_cells[bit]];
        ++*completed_operations;
    }
    memcpy(final_state, current, cell_count);
    free(current); free(next); free(active_flags);
    free(active_targets); free(changed_sources);
    free(input_reverse_offsets); free(input_reverse_targets);
    free(input_cursor); free(previous_inputs);
    return RBC_NATIVE_OK;
}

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
) {
    static const uint8_t hamming3[8][7] = {
        {0,0,0,0,0,0,0}, {1,1,1,1,1,1,1},
        {1,1,1,0,0,0,0}, {1,0,0,1,1,0,0},
        {1,0,0,0,0,1,1}, {0,1,0,1,0,1,0},
        {0,1,0,0,1,0,1}, {0,0,1,1,0,0,1}
    };
    if (!cell_count || !input_count || !stream_code_inputs ||
        !initial_state || !final_state || !idle_inputs ||
        (byte_count && !ascii_bytes) ||
        !reverse_offsets) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (byte_count > maximum_ascii_bytes)
        return RBC_NATIVE_STREAM_CAPACITY;
    if (byte_count > SIZE_MAX / 3 || byte_count * 3 > SIZE_MAX / input_count ||
        byte_count * 3 == SIZE_MAX || input_count > SIZE_MAX / 5 ||
        cell_count > SIZE_MAX / sizeof(uint32_t)) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    if (stream_reset_input >= input_count || stream_append_input >= input_count ||
        stream_replace_input >= input_count || stream_write_input >= input_count ||
        stream_end_input >= input_count || (append != 0 && append != 1) ||
        ready_cell >= cell_count || overflow_cell >= cell_count ||
        end_valid_cell >= cell_count) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t bit = 0; bit < 7; ++bit) {
        if ((size_t)stream_code_inputs[bit] >= input_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    int status = rbc_validate_sparse_graph(
        cell_count, input_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    status = rbc_validate_binary_inputs(input_count, idle_inputs);
    if (status != RBC_NATIVE_OK) return status;

    uint8_t *current = (uint8_t *)malloc(cell_count);
    uint8_t *inputs = (uint8_t *)calloc(input_count, 1);
    size_t init_frame_count = append ? 2 : 3;
    uint8_t *reset_frames = (uint8_t *)calloc(init_frame_count * input_count, 1);
    uint8_t *end_frames = (uint8_t *)calloc(5 * input_count, 1);
    uint8_t *rearm_frames = (uint8_t *)calloc(3 * input_count, 1);
    if (!current || !inputs || !reset_frames || !end_frames || !rearm_frames) {
        free(current); free(inputs); free(reset_frames); free(end_frames);
        free(rearm_frames);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(current, initial_state, cell_count);
    memcpy(inputs, idle_inputs, input_count);
    for (size_t frame = 0; frame < 2; ++frame) {
        memcpy(reset_frames + frame * input_count, idle_inputs, input_count);
        reset_frames[frame * input_count + stream_reset_input] = 1;
        reset_frames[frame * input_count +
                     (append ? stream_append_input : stream_replace_input)] = 1;
    }
    if (!append) memcpy(reset_frames + 2 * input_count, idle_inputs, input_count);
    uint8_t *next = (uint8_t *)malloc(cell_count);
    if (!next) {
        free(current); free(inputs); free(reset_frames); free(end_frames);
        free(rearm_frames);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    status = rbc_sparse_run_final(
        cell_count, input_count, init_frame_count, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, current, reset_frames, next);
    if (status != RBC_NATIVE_OK) goto append_cleanup;
    memcpy(current, next, cell_count);
    size_t ticks = 0;
    status = rbc_sparse_run_until_signal_event_driven(
        cell_count, input_count, ready_cell, 100, thresholds,
        recurrent_offsets, recurrent_sources, recurrent_weights, input_offsets,
        input_sources, input_weights, reverse_offsets, reverse_targets,
        current, inputs, next, &ticks);
    if (status != RBC_NATIVE_OK) goto append_cleanup;
    memcpy(current, next, cell_count);
    if (!current[ready_cell]) {
        status = current[overflow_cell] ? RBC_NATIVE_STREAM_CAPACITY
                                        : RBC_NATIVE_TICK_LIMIT;
        goto append_cleanup;
    }

    const size_t operation_count = byte_count * 3;
    if (operation_count) {
        if (operation_count > SIZE_MAX / sizeof(size_t) - 1 ||
            operation_count > SIZE_MAX / sizeof(uint32_t) ||
            operation_count > SIZE_MAX / input_count) {
            status = RBC_NATIVE_SIZE_OVERFLOW;
            goto append_cleanup;
        }
        size_t *frame_offsets = (size_t *)malloc(
            (operation_count + 1) * sizeof(size_t));
        uint8_t *write_frames = (uint8_t *)malloc(
            operation_count * input_count);
        uint32_t *done_cells = (uint32_t *)malloc(
            operation_count * sizeof(uint32_t));
        size_t *operation_ticks = (size_t *)malloc(
            operation_count * sizeof(size_t));
        if (!frame_offsets || !write_frames || !done_cells || !operation_ticks) {
            free(frame_offsets); free(write_frames); free(done_cells);
            free(operation_ticks);
            status = RBC_NATIVE_ALLOCATION_FAILURE;
            goto append_cleanup;
        }
        frame_offsets[0] = 0;
        for (size_t operation = 0; operation < operation_count; ++operation) {
            frame_offsets[operation + 1] = operation + 1;
            done_cells[operation] = (uint32_t)ready_cell;
            memcpy(write_frames + operation * input_count,
                   idle_inputs, input_count);
            uint8_t byte = ascii_bytes[operation / 3];
            if (byte > 0x7f) {
                status = RBC_NATIVE_NON_ASCII_OUTPUT;
                break;
            }
            size_t shift = (operation % 3) * 3;
            uint8_t symbol = (uint8_t)((byte >> shift) & 7u);
            uint8_t *frame = write_frames + operation * input_count;
            frame[stream_write_input] = 1;
            for (size_t bit = 0; bit < 7; ++bit)
                frame[stream_code_inputs[bit]] = hamming3[symbol][bit];
        }
        if (status == RBC_NATIVE_OK) {
            size_t completed = 0;
            status = rbc_sparse_run_event_batch(
                cell_count, input_count, operation_count, operation_count, 0,
                100, thresholds, recurrent_offsets, recurrent_sources,
                recurrent_weights, input_offsets, input_sources, input_weights,
                reverse_offsets, reverse_targets, frame_offsets, write_frames,
                inputs, done_cells, NULL, current, next, operation_ticks, NULL,
                &completed);
            if (status == RBC_NATIVE_TICK_LIMIT && next[overflow_cell]) {
                /* Preserve the recurrently produced overflow transition for
                 * the caller's UNKNOWN response path. Returning `current`
                 * here would report capacity while hiding the very RBC
                 * signal that caused it. The caller still rolls the failed
                 * append back from durable memory. */
                memcpy(current, next, cell_count);
                status = RBC_NATIVE_STREAM_CAPACITY;
            }
            if (status == RBC_NATIVE_OK) memcpy(current, next, cell_count);
        }
        free(frame_offsets); free(write_frames); free(done_cells);
        free(operation_ticks);
        if (status != RBC_NATIVE_OK) goto append_cleanup;
    }

    for (size_t frame = 0; frame < 5; ++frame) {
        memcpy(end_frames + frame * input_count, idle_inputs, input_count);
    }
    for (size_t frame = 0; frame < 4; ++frame)
        end_frames[frame * input_count + stream_end_input] = 1;
    status = rbc_sparse_run_final(
        cell_count, input_count, 5, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, current, end_frames, next);
    if (status != RBC_NATIVE_OK) goto append_cleanup;
    memcpy(current, next, cell_count);
    if (!current[end_valid_cell]) {
        status = current[overflow_cell] ? RBC_NATIVE_STREAM_CAPACITY
                                        : RBC_NATIVE_TICK_LIMIT;
        goto append_cleanup;
    }
    for (size_t frame = 0; frame < 3; ++frame)
        memcpy(rearm_frames + frame * input_count, idle_inputs, input_count);
    for (size_t frame = 0; frame < 2; ++frame)
        rearm_frames[frame * input_count + stream_reset_input] = 1;
    status = rbc_sparse_run_final(
        cell_count, input_count, 3, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, current, rearm_frames, next);
    if (status != RBC_NATIVE_OK) goto append_cleanup;
    memcpy(current, next, cell_count);
    if (!current[ready_cell]) {
        status = current[overflow_cell] ? RBC_NATIVE_STREAM_CAPACITY
                                        : RBC_NATIVE_TICK_LIMIT;
        goto append_cleanup;
    }
    memcpy(final_state, current, cell_count);
    status = RBC_NATIVE_OK;

append_cleanup:
    if (status != RBC_NATIVE_OK) memcpy(final_state, current, cell_count);
    free(current); free(next); free(inputs); free(reset_frames);
    free(end_frames); free(rearm_frames);
    return status;
}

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
) {
    if (!cell_count || !input_count || !initial_state || !final_state ||
        !payload_length || !appended || request_cell >= cell_count ||
        !query_capacity || !query_one_cells || !query_filled_cells ||
        query_capacity > SIZE_MAX / 7) {
        return RBC_NATIVE_NULL_POINTER;
    }
    int status = rbc_validate_binary_inputs(cell_count, initial_state);
    if (status != RBC_NATIVE_OK) return status;
    *payload_length = 0;
    *appended = 0;
    if (!initial_state[request_cell]) {
        memcpy(final_state, initial_state, cell_count);
        return RBC_NATIVE_OK;
    }
    for (size_t slot = 0; slot < query_capacity; ++slot) {
        if ((size_t)query_filled_cells[slot] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        for (size_t bit = 0; bit < 7; ++bit)
            if ((size_t)query_one_cells[slot * 7 + bit] >= cell_count)
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    uint8_t *payload = (uint8_t *)malloc(query_capacity);
    if (!payload) return RBC_NATIVE_ALLOCATION_FAILURE;
    size_t length = 0;
    int gap = 0;
    for (size_t slot = 0; slot < query_capacity; ++slot) {
        if (!initial_state[query_filled_cells[slot]]) {
            gap = 1;
            continue;
        }
        if (gap) {
            free(payload);
            return RBC_NATIVE_QUERY_GAP;
        }
        uint8_t value = 0;
        for (size_t bit = 0; bit < 7; ++bit)
            value |= (uint8_t)(initial_state[query_one_cells[slot * 7 + bit]] << bit);
        if (value > 0x7f) {
            free(payload);
            return RBC_NATIVE_QUERY_NON_ASCII;
        }
        payload[length++] = value;
    }
    if (!length) {
        free(payload);
        return RBC_NATIVE_QUERY_EMPTY;
    }
    status = rbc_sparse_stream_write_ascii(
        cell_count, input_count, maximum_ascii_bytes,
        stream_reset_input, stream_append_input, stream_replace_input,
        stream_write_input, stream_end_input, 1, stream_code_inputs,
        ready_cell, overflow_cell, end_valid_cell, payload, length, idle_inputs,
        thresholds, recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights,
        reverse_offsets, reverse_targets, initial_state, final_state);
    free(payload);
    if (status == RBC_NATIVE_OK) {
        *payload_length = length;
        *appended = 1;
    }
    return status;
}

static int rbc_sparse_run_recurrent_response_with_idle(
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
    const uint8_t *initial_state, const uint8_t *idle_inputs,
    uint8_t *persistent_state, uint8_t *response_bytes,
    size_t response_capacity, size_t *response_length
) {
    if (!initial_state || !idle_inputs || !persistent_state ||
        !response_bytes || !response_length || !stream_ascii_bit_cells ||
        (fixed_slot_count && (!fixed_valid_cells || !fixed_ascii_bit_cells)) ||
        !stream_operation_count || !response_capacity || !input_count) {
        return RBC_NATIVE_NULL_POINTER;
    }
    if (stream_request_cell >= cell_count || operation_done_cell >= cell_count ||
        stream_event_cell >= cell_count || stream_valid_cell >= cell_count ||
        stream_done_cell >= cell_count) {
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    if (response_capacity < stream_operation_count - 1 ||
        stream_operation_count > SIZE_MAX / sizeof(size_t) - 1 ||
        stream_operation_count > SIZE_MAX / sizeof(uint32_t) ||
        stream_operation_count > SIZE_MAX / 9 ||
        stream_operation_count > SIZE_MAX / 16 ||
        stream_operation_count * 16 > SIZE_MAX / input_count ||
        input_count > SIZE_MAX / 2) {
        return RBC_NATIVE_SIZE_OVERFLOW;
    }
    *response_length = 0;
    for (size_t bit = 0; bit < 7; ++bit) {
        if ((size_t)stream_ascii_bit_cells[bit] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    }
    for (size_t slot = 0; slot < fixed_slot_count; ++slot) {
        if ((size_t)fixed_valid_cells[slot] >= cell_count)
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        for (size_t bit = 0; bit < 7; ++bit) {
            if ((size_t)fixed_ascii_bit_cells[slot * 7 + bit] >= cell_count)
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
    }

    if (initial_state[stream_request_cell]) {
        const size_t frames_per_operation = 16;
        size_t frame_count = stream_operation_count * frames_per_operation;
        size_t *frame_offsets = (size_t *)malloc(
            (stream_operation_count + 1) * sizeof(size_t));
        uint8_t *frames = (uint8_t *)malloc(frame_count * input_count);
        uint32_t *done_cells = (uint32_t *)malloc(
            stream_operation_count * sizeof(uint32_t));
        uint32_t readout_cells[9];
        size_t *ticks = (size_t *)malloc(stream_operation_count * sizeof(size_t));
        uint8_t *readouts = (uint8_t *)malloc(stream_operation_count * 9);
        size_t completed = 0;
        if (!frame_offsets || !frames || !done_cells || !ticks || !readouts) {
            free(frame_offsets); free(frames); free(done_cells);
            free(ticks); free(readouts);
            return RBC_NATIVE_ALLOCATION_FAILURE;
        }
        for (size_t op = 0; op <= stream_operation_count; ++op)
            frame_offsets[op] = op * frames_per_operation;
        for (size_t frame = 0; frame < frame_count; ++frame)
            memcpy(frames + frame * input_count, idle_inputs, input_count);
        for (size_t op = 0; op < stream_operation_count; ++op)
            done_cells[op] = (uint32_t)stream_event_cell;
        readout_cells[0] = (uint32_t)stream_valid_cell;
        for (size_t bit = 0; bit < 7; ++bit)
            readout_cells[1 + bit] = stream_ascii_bit_cells[bit];
        readout_cells[8] = (uint32_t)stream_done_cell;
        int status = rbc_sparse_run_event_batch(
            cell_count, input_count, stream_operation_count, frame_count, 9,
            stream_max_settle_ticks, thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets, input_sources,
            input_weights, reverse_offsets, reverse_targets, frame_offsets,
            frames, idle_inputs, done_cells, readout_cells, initial_state,
            persistent_state, ticks, readouts, &completed);
        free(frame_offsets); free(frames); free(done_cells); free(ticks);
        if (status != RBC_NATIVE_OK) {
            free(readouts);
            return status;
        }
        int reached_eof = 0;
        for (size_t op = 0; op < completed; ++op) {
            const uint8_t *sample = readouts + op * 9;
            if (sample[8]) {
                reached_eof = 1;
                break;
            }
            if (sample[0]) {
                uint8_t value = 0;
                for (size_t bit = 0; bit < 7; ++bit)
                    value |= (uint8_t)(sample[1 + bit] << bit);
                if (value > 0x7f) {
                    free(readouts);
                    return RBC_NATIVE_NON_ASCII_OUTPUT;
                }
                if (*response_length >= response_capacity) {
                    free(readouts);
                    return RBC_NATIVE_SIZE_OVERFLOW;
                }
                response_bytes[(*response_length)++] = value;
            }
        }
        free(readouts);
        if (!reached_eof) return RBC_NATIVE_MISSING_EOF;

        /* Give recurrent post-scan response rails four ordinary network ticks
         * after EOF. The compact content frame may contain a short recurrent
         * validity chain (slot validity -> fault aggregation -> printable or
         * UNKNOWN rail -> output bits). This remains RBC execution: the
         * executor only advances transitions and transports whichever fixed
         * response cells are active. */
        if (fixed_slot_count) {
            uint8_t *settled = (uint8_t *)malloc(cell_count);
            if (!settled) return RBC_NATIVE_ALLOCATION_FAILURE;
            for (size_t settle_tick = 0; settle_tick < 4; ++settle_tick) {
                rbc_compute_sparse_tick(
                    cell_count, input_count, thresholds, recurrent_offsets,
                    recurrent_sources, recurrent_weights, input_offsets,
                    input_sources, input_weights, persistent_state, idle_inputs,
                    settled);
                memcpy(persistent_state, settled, cell_count);
            }
            free(settled);

            /* The final fixed slot is a recurrent post-stream response
             * sentinel. When active, transport all preceding active ASCII
             * slots in order; otherwise preserve the recalled stream. */
            const size_t sentinel_slot = fixed_slot_count - 1;
            if (persistent_state[fixed_valid_cells[sentinel_slot]]) {
                *response_length = 0;
                for (size_t slot = 0; slot < sentinel_slot; ++slot) {
                    if (!persistent_state[fixed_valid_cells[slot]]) continue;
                    uint8_t value = 0;
                    for (size_t bit = 0; bit < 7; ++bit)
                        value |= (uint8_t)(persistent_state[
                            fixed_ascii_bit_cells[slot * 7 + bit]] << bit);
                    if (value > 0x7f) return RBC_NATIVE_NON_ASCII_OUTPUT;
                    if (*response_length >= response_capacity)
                        return RBC_NATIVE_SIZE_OVERFLOW;
                    response_bytes[(*response_length)++] = value;
                }
                if (!*response_length) return RBC_NATIVE_NO_OUTPUT;
            }
        }
        return RBC_NATIVE_OK;
    }

    size_t ticks = 0;
    int status = rbc_sparse_run_until_signal_event_driven(
        cell_count, input_count, operation_done_cell, operation_max_ticks,
        thresholds, recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, initial_state, idle_inputs, persistent_state, &ticks);
    if (status != RBC_NATIVE_OK) return status;
    uint8_t *readout_state = (uint8_t *)malloc(cell_count);
    uint8_t *two_frames = input_count ? (uint8_t *)malloc(2 * input_count) : NULL;
    if (!readout_state || (input_count && !two_frames)) {
        free(readout_state); free(two_frames);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    if (input_count) {
        memcpy(two_frames, idle_inputs, input_count);
        memcpy(two_frames + input_count, idle_inputs, input_count);
    }
    status = rbc_sparse_run_final(
        cell_count, input_count, 2, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, persistent_state, two_frames, readout_state);
    free(two_frames);
    if (status != RBC_NATIVE_OK) {
        free(readout_state);
        return status;
    }
    for (size_t slot = 0; slot < fixed_slot_count; ++slot) {
        if (!readout_state[fixed_valid_cells[slot]]) continue;
        uint8_t value = 0;
        for (size_t bit = 0; bit < 7; ++bit)
            value |= (uint8_t)(readout_state[fixed_ascii_bit_cells[slot * 7 + bit]] << bit);
        if (value > 0x7f) {
            free(readout_state);
            return RBC_NATIVE_NON_ASCII_OUTPUT;
        }
        if (*response_length >= response_capacity) {
            free(readout_state);
            return RBC_NATIVE_SIZE_OVERFLOW;
        }
        response_bytes[(*response_length)++] = value;
    }
    free(readout_state);
    return *response_length ? RBC_NATIVE_OK : RBC_NATIVE_NO_OUTPUT;
}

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
) {
    if (!input_count || !idle_ascii_input_cells ||
        idle_char_valid_input >= input_count ||
        (idle_char_valid_level != 0 && idle_char_valid_level != 1) ||
        idle_ascii_value > 0x7f)
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    uint8_t *idle_inputs = (uint8_t *)calloc(input_count, 1);
    if (!idle_inputs) return RBC_NATIVE_ALLOCATION_FAILURE;
    for (size_t bit = 0; bit < 7; ++bit) {
        if ((size_t)idle_ascii_input_cells[bit] >= input_count) {
            free(idle_inputs);
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
        idle_inputs[idle_ascii_input_cells[bit]] = (idle_ascii_value >> bit) & 1u;
    }
    idle_inputs[idle_char_valid_input] = (uint8_t)idle_char_valid_level;
    int status = rbc_sparse_run_recurrent_response_with_idle(
        cell_count, input_count, stream_request_cell, operation_done_cell,
        stream_event_cell, stream_valid_cell, stream_done_cell,
        stream_ascii_bit_cells, stream_operation_count,
        stream_max_settle_ticks, operation_max_ticks, fixed_slot_count,
        fixed_valid_cells, fixed_ascii_bit_cells, thresholds,
        recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, initial_state, idle_inputs, persistent_state,
        response_bytes, response_capacity, response_length);
    free(idle_inputs);
    return status;
}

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
    uint8_t idle_ascii_value, size_t rescan_request_cell,
    size_t stream_rearm_input, size_t stream_decoder_reset_input,
    size_t stream_read_all_input,
    uint8_t *persistent_state, uint8_t *response_bytes,
    size_t response_capacity, size_t *response_length
) {
    int status = rbc_sparse_run_recurrent_response(
        cell_count, input_count, stream_request_cell, operation_done_cell,
        stream_event_cell, stream_valid_cell, stream_done_cell,
        stream_ascii_bit_cells, stream_operation_count,
        stream_max_settle_ticks, operation_max_ticks, fixed_slot_count,
        fixed_valid_cells, fixed_ascii_bit_cells, thresholds,
        recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, initial_state, idle_ascii_input_cells,
        idle_char_valid_input, idle_char_valid_level, idle_ascii_value,
        persistent_state, response_bytes, response_capacity, response_length);
    if (status != RBC_NATIVE_OK || rescan_request_cell >= cell_count)
        return status;
    if (!persistent_state[rescan_request_cell])
        return status;
    if (stream_rearm_input >= input_count ||
        stream_decoder_reset_input >= input_count ||
        stream_read_all_input >= input_count)
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;

    uint8_t *frames = (uint8_t *)calloc(5u, input_count);
    uint8_t *reset_state = (uint8_t *)malloc(cell_count);
    uint8_t *next_state = (uint8_t *)malloc(cell_count);
    if (!frames || !reset_state || !next_state) {
        free(frames); free(reset_state); free(next_state);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    memcpy(reset_state, persistent_state, cell_count);
    frames[stream_rearm_input] = 1;
    frames[input_count + stream_rearm_input] = 1;
    frames[2u * input_count + stream_decoder_reset_input] = 1;
    frames[3u * input_count + stream_read_all_input] = 1;
    frames[4u * input_count + stream_read_all_input] = 1;
    int reset_status = rbc_sparse_run_final(
        cell_count, input_count, 5, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, reset_state, frames, next_state);
    free(frames); free(reset_state);
    if (reset_status != RBC_NATIVE_OK) {
        free(next_state);
        return reset_status;
    }
    memcpy(persistent_state, next_state, cell_count);
    free(next_state);
    uint8_t *second_initial = (uint8_t *)malloc(cell_count);
    if (!second_initial) return RBC_NATIVE_ALLOCATION_FAILURE;
    memcpy(second_initial, persistent_state, cell_count);
    int second_status = rbc_sparse_run_recurrent_response(
        cell_count, input_count, stream_request_cell, operation_done_cell,
        stream_event_cell, stream_valid_cell, stream_done_cell,
        stream_ascii_bit_cells, stream_operation_count,
        stream_max_settle_ticks, operation_max_ticks, fixed_slot_count,
        fixed_valid_cells, fixed_ascii_bit_cells, thresholds,
        recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, second_initial, idle_ascii_input_cells,
        idle_char_valid_input, idle_char_valid_level, idle_ascii_value,
        persistent_state, response_bytes, response_capacity, response_length);
    free(second_initial);
    return second_status;
}

static void capture_behavior_output(
    const rbc_binarybot_interaction_config *config,
    const uint8_t *state, size_t cell_count
) {
    if (!config->behavior_output_values ||
        config->behavior_output_valid_cell >= cell_count ||
        !config->behavior_output_bit_cells)
        return;
    config->behavior_output_values[0] =
        state[config->behavior_output_valid_cell];
    for (size_t bit = 0; bit < 3; ++bit) {
        size_t cell = config->behavior_output_bit_cells[bit];
        config->behavior_output_values[bit + 1] =
            cell < cell_count ? state[cell] : 0;
    }
    if (config->behavior_flag_values && config->behavior_flag_cells) {
        for (size_t flag = 0; flag < 3; ++flag) {
            size_t cell = config->behavior_flag_cells[flag];
            config->behavior_flag_values[flag] =
                cell < cell_count ? state[cell] : 0;
        }
        if (config->behavior_hostile_source_count &&
            config->behavior_hostile_sources) {
            uint8_t any_hostile = 0;
            for (size_t index = 0; index < config->behavior_hostile_source_count; ++index) {
                size_t cell = config->behavior_hostile_sources[index];
                if (cell < cell_count && state[cell]) {
                    any_hostile = 1;
                    break;
                }
            }
            config->behavior_flag_values[0] = any_hostile;
        }
    }
}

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
) {
    if (!cell_count || !input_count || !config || !initial_state ||
        !persistent_state || !response_bytes || !response_length ||
        !config->command_ascii_bit_inputs || !config->query_one_cells ||
        !config->query_filled_cells || !config->stream_code_inputs ||
        !config->stream_ascii_output_bit_cells ||
        config->clear_request_cell >= cell_count ||
        (config->fixed_slot_count && (!config->fixed_valid_cells ||
                                      !config->fixed_ascii_bit_cells)) ||
        (command_byte_count && !command_ascii_bytes))
        return RBC_NATIVE_NULL_POINTER;

    uint8_t *command_state = (uint8_t *)malloc(cell_count);
    uint8_t *append_state = (uint8_t *)malloc(cell_count);
    uint8_t *append_idle = (uint8_t *)calloc(input_count, 1);
    if (!command_state || !append_state || !append_idle) {
        free(command_state);
        free(append_state);
        free(append_idle);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }

    int status = rbc_sparse_run_ascii_command(
        cell_count, input_count, command_byte_count,
        config->command_maximum_ascii_bytes,
        config->command_reset_ticks, config->command_end_ticks,
        config->command_settle_ticks, config->command_ascii_bit_inputs,
        config->command_reset_input, config->command_end_input,
        config->command_char_valid_input, config->command_stream_reset_input,
        config->command_stream_ascii_reset_input, command_ascii_bytes,
        thresholds, recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, initial_state,
        command_state);
    if (status != RBC_NATIVE_OK) goto cleanup;
    /* Capture the completed native command frame before later response
     * transport clears frame-owned cells. */
    capture_behavior_output(config, command_state, cell_count);

    /* The parser-owned frame controller is the completion boundary for the
     * short-END command path.  It is a recurrent rail, not a host timing
     * guess: an installed graph must assert CLEAR after end_tail reaches the
     * native tick counter.  Older graphs without the port retain their
     * explicit request-wait behavior. */
    if (config->frame_clear_cell < cell_count &&
        !command_state[config->frame_clear_cell]) {
        size_t frame_ticks = 0;
        status = rbc_sparse_run_until_signal(
            cell_count, input_count, config->frame_clear_cell,
            config->operation_max_ticks,
            thresholds, recurrent_offsets, recurrent_sources,
            recurrent_weights, input_offsets, input_sources, input_weights,
            command_state, append_idle, command_state, &frame_ticks);
        if (status != RBC_NATIVE_OK) goto cleanup;
    }

    /* The command frame is only the external byte boundary. If no recurrent
     * request/ready rail is visible yet, keep ticking the opaque graph until
     * one appears. This removes the old fixed END/settle guess without
     * selecting a route in the host: the graph still asserts the rail, and
     * the existing service code merely transports it. */
    /* operation_done is a response/output rail, not an input transaction
     * request.  In short END frames it can assert before the recurrent parser
     * has propagated append/read/remember/recall.  Treating it as an early
     * ready signal makes the host service an empty request and return status 7.
     * Wait for an actual recurrent request; operation_done remains owned by
     * the response transport below. */
    if (!command_state[config->clear_request_cell] &&
        !command_state[config->append_request_cell] &&
        !command_state[config->stream_request_cell] &&
        (config->request_remember_cell >= cell_count ||
         !command_state[config->request_remember_cell]) &&
        (config->request_recall_cell >= cell_count ||
         !command_state[config->request_recall_cell]) &&
        (config->request_revoke_cell >= cell_count ||
         !command_state[config->request_revoke_cell]) &&
        (config->unsupported_done_cell >= cell_count ||
         !command_state[config->unsupported_done_cell]) &&
        (config->find_request_cell >= cell_count ||
         !command_state[config->find_request_cell]) &&
        (config->find_pair_request_cell >= cell_count ||
         !command_state[config->find_pair_request_cell]) &&
        (config->lookup_pair_request_cell >= cell_count ||
         !command_state[config->lookup_pair_request_cell]) &&
        (config->lookup_triple_request_cell >= cell_count ||
         !command_state[config->lookup_triple_request_cell]) &&
        (config->request_pair_xor_cell >= cell_count ||
         !command_state[config->request_pair_xor_cell]) &&
        (config->request_pair_equal_cell >= cell_count ||
         !command_state[config->request_pair_equal_cell]) &&
        (config->request_pair_operation_cell >= cell_count ||
         !command_state[config->request_pair_operation_cell]) &&
        (config->replace_done_cell >= cell_count ||
         !command_state[config->replace_done_cell])) {
        uint32_t request_cells[16];
        size_t request_count = 0;
        const size_t declared_requests[] = {
            config->clear_request_cell, config->append_request_cell,
            config->stream_request_cell,
            config->request_remember_cell, config->request_recall_cell,
            config->request_revoke_cell,
            config->unsupported_done_cell,
            config->recognized_request_cell,
            config->find_request_cell,
            config->find_pair_request_cell,
            config->lookup_pair_request_cell,
            config->lookup_triple_request_cell,
            config->request_pair_xor_cell,
            config->request_pair_equal_cell,
            config->request_pair_operation_cell,
            config->replace_done_cell,
        };
        for (size_t index = 0;
             index < sizeof(declared_requests) / sizeof(declared_requests[0]);
             ++index) {
            const size_t cell = declared_requests[index];
            if (cell >= cell_count) continue;
            int duplicate = 0;
            for (size_t prior = 0; prior < request_count; ++prior)
                if (request_cells[prior] == (uint32_t)cell) duplicate = 1;
            if (!duplicate) request_cells[request_count++] = (uint32_t)cell;
        }
        if (!request_count) {
            status = RBC_NATIVE_TICK_LIMIT;
            goto cleanup;
        }
        size_t request_ticks = 0;
        status = rbc_sparse_run_until_any_signal(
            cell_count, input_count, request_cells, request_count,
            config->operation_max_ticks < 256 ? config->operation_max_ticks : 256,
            thresholds, recurrent_offsets,
            recurrent_sources, recurrent_weights, input_offsets, input_sources,
            input_weights, command_state, append_idle, command_state,
            &request_ticks);
        if (status != RBC_NATIVE_OK) goto cleanup;

        /* Recognition is only an intermediate parser milestone. If it was
         * the first rail to arrive, keep the same recurrent state and wait
         * again without that generic rail so FIND/LOOKUP/PAIR and delayed
         * replacement requests can reach their concrete service rail. */
        int recognized_only =
            config->recognized_request_cell < cell_count &&
            command_state[config->recognized_request_cell];
        for (size_t index = 0;
             index < sizeof(declared_requests) / sizeof(declared_requests[0]);
             ++index) {
            size_t cell = declared_requests[index];
            if (cell >= cell_count || cell == config->recognized_request_cell)
                continue;
            if (command_state[cell]) {
                recognized_only = 0;
                break;
            }
        }
        if (recognized_only) {
            uint32_t followup_cells[16];
            size_t followup_count = 0;
            for (size_t index = 0;
                 index < sizeof(declared_requests) / sizeof(declared_requests[0]);
                 ++index) {
                size_t cell = declared_requests[index];
                if (cell >= cell_count || cell == config->recognized_request_cell)
                    continue;
                int duplicate = 0;
                for (size_t prior = 0; prior < followup_count; ++prior)
                    if (followup_cells[prior] == (uint32_t)cell) duplicate = 1;
                if (!duplicate) followup_cells[followup_count++] = (uint32_t)cell;
            }
            if (!followup_count) {
                status = RBC_NATIVE_TICK_LIMIT;
                goto cleanup;
            }
            status = rbc_sparse_run_until_any_signal(
                cell_count, input_count, followup_cells, followup_count,
                config->operation_max_ticks < 256 ? config->operation_max_ticks : 256,
                thresholds, recurrent_offsets, recurrent_sources,
                recurrent_weights, input_offsets, input_sources, input_weights,
                command_state, append_idle, command_state, &request_ticks);
            if (status != RBC_NATIVE_OK) goto cleanup;
        }
    }

    /* UNKNOWN is a recurrently published terminal response for an
     * unsupported command. It is distinct from operation_done: the latter
     * may assert early during a valid short frame, while unsupported_done
     * means the parser itself has rejected the command. A generic
     * recognized-request rail is not terminal because valid commands can
     * assert it before their concrete request/completion rail. */
    if ((config->unsupported_done_cell < cell_count &&
         command_state[config->unsupported_done_cell]) &&
        !command_state[config->clear_request_cell] &&
        !command_state[config->append_request_cell] &&
        !command_state[config->stream_request_cell] &&
        (config->request_remember_cell >= cell_count ||
         !command_state[config->request_remember_cell]) &&
        (config->request_recall_cell >= cell_count ||
         !command_state[config->request_recall_cell]) &&
         (config->request_revoke_cell >= cell_count ||
          !command_state[config->request_revoke_cell]) &&
        (config->replace_done_cell >= cell_count ||
         !command_state[config->replace_done_cell])) {
        status = RBC_NATIVE_NO_OUTPUT;
        goto cleanup;
    }

    size_t ignored_payload_length = 0;
    int ignored_appended = 0;
    if (command_state[config->clear_request_cell]) {
        /* RBC explicitly requested erasure. The executor performs only the
         * generic empty replacement transaction; it does not parse a word or
         * decide whether memory should be cleared. */
        status = rbc_sparse_stream_write_ascii(
            cell_count, input_count, config->append_maximum_ascii_bytes,
            config->stream_reset_input, config->stream_append_input,
            config->stream_replace_input, config->stream_write_input,
            config->stream_end_input, 0, config->stream_code_inputs,
            config->stream_ready_cell, config->stream_overflow_cell,
            config->stream_end_valid_cell, NULL, 0, append_idle, thresholds,
            recurrent_offsets, recurrent_sources, recurrent_weights,
            input_offsets, input_sources, input_weights, reverse_offsets,
            reverse_targets, command_state, append_state);
        if (status == RBC_NATIVE_OK &&
            command_state[config->append_request_cell]) {
            /* RBC requested an append and also proved that no live owner
             * remains. The first recurrent request clears only this selected
             * opaque page; now service its still-active append request from
             * the same recurrently captured query symbols. */
            status = rbc_sparse_append_requested_ascii(
                cell_count, input_count, config->append_maximum_ascii_bytes,
                config->append_request_cell, config->query_capacity,
                config->query_one_cells, config->query_filled_cells,
                config->stream_reset_input, config->stream_append_input,
                config->stream_replace_input, config->stream_write_input,
                config->stream_end_input, config->stream_code_inputs,
                config->stream_ready_cell, config->stream_overflow_cell,
                config->stream_end_valid_cell, append_idle, thresholds,
                recurrent_offsets, recurrent_sources, recurrent_weights,
                input_offsets, input_sources, input_weights, reverse_offsets,
                reverse_targets, append_state, command_state,
                &ignored_payload_length, &ignored_appended);
            if (status == RBC_NATIVE_OK)
                memcpy(append_state, command_state, cell_count);
        }
    } else {
        status = rbc_sparse_append_requested_ascii(
            cell_count, input_count, config->append_maximum_ascii_bytes,
            config->append_request_cell, config->query_capacity,
            config->query_one_cells, config->query_filled_cells,
            config->stream_reset_input, config->stream_append_input,
            config->stream_replace_input, config->stream_write_input,
            config->stream_end_input, config->stream_code_inputs,
            config->stream_ready_cell, config->stream_overflow_cell,
            config->stream_end_valid_cell, append_idle, thresholds,
            recurrent_offsets, recurrent_sources, recurrent_weights,
            input_offsets, input_sources, input_weights, reverse_offsets,
            reverse_targets, command_state, append_state,
            &ignored_payload_length, &ignored_appended);
    }
    if (status == RBC_NATIVE_STREAM_CAPACITY &&
        append_state[config->stream_overflow_cell]) {
        /* The recurrent stream raised its own overflow rail. Let its fixed
         * response cells settle and transport their ASCII output, while
         * discarding the transient failed-append state so the durable memory
         * remains exactly unchanged. No host-generated UNKNOWN text or
         * command interpretation is involved. */
        uint8_t *overflow_result = (uint8_t *)malloc(cell_count);
        if (!overflow_result) {
            status = RBC_NATIVE_ALLOCATION_FAILURE;
            goto cleanup;
        }
        memcpy(persistent_state, initial_state, cell_count);
        status = rbc_sparse_run_recurrent_response(
            cell_count, input_count, config->stream_request_cell,
            config->operation_done_cell, config->stream_event_cell,
            config->stream_valid_cell, config->stream_done_cell,
            config->stream_ascii_output_bit_cells,
            config->stream_operation_count, config->stream_max_settle_ticks,
            config->operation_max_ticks, config->fixed_slot_count,
            config->fixed_valid_cells, config->fixed_ascii_bit_cells,
            thresholds, recurrent_offsets, recurrent_sources,
            recurrent_weights, input_offsets, input_sources, input_weights,
            reverse_offsets, reverse_targets, append_state,
            config->response_idle_ascii_input_cells,
            config->response_idle_char_valid_input,
            config->response_idle_char_valid_level,
            config->response_idle_ascii_value, overflow_result,
            response_bytes, config->response_capacity, response_length);
        free(overflow_result);
        goto cleanup;
    }
    if (status != RBC_NATIVE_OK) goto cleanup;

    status = rbc_sparse_run_recurrent_response(
        cell_count, input_count, config->stream_request_cell,
        config->operation_done_cell, config->stream_event_cell,
        config->stream_valid_cell, config->stream_done_cell,
        config->stream_ascii_output_bit_cells,
        config->stream_operation_count, config->stream_max_settle_ticks,
        config->operation_max_ticks, config->fixed_slot_count,
        config->fixed_valid_cells, config->fixed_ascii_bit_cells,
        thresholds, recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, append_state,
        config->response_idle_ascii_input_cells,
        config->response_idle_char_valid_input,
        config->response_idle_char_valid_level,
        config->response_idle_ascii_value, persistent_state,
        response_bytes, config->response_capacity, response_length);

cleanup:
    /* The hostile decision is made by recurrent cells and captured before
     * frame cleanup. If the ordinary parser has no user-facing response,
     * publish the native boundary token selected by that captured decision.
     * This is transport only: the executor does not inspect command bytes or
     * classify language, and the detector-deleted graph cannot reach it. */
    if (status == RBC_NATIVE_NO_OUTPUT && response_length && response_bytes &&
        config && config->behavior_output_valid_cell < cell_count &&
        config->behavior_flag_values) {
        response_bytes[0] = (uint8_t)(config->behavior_flag_values[0] ? 's' : 'n');
        *response_length = 1;
        status = RBC_NATIVE_OK;
    }
    free(command_state);
    free(append_state);
    free(append_idle);
    return status;
}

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
) {
    if (!database_path || !config || !thresholds || !recurrent_offsets ||
        !input_offsets || !persistent_state_out || !response_bytes ||
        !response_length || !cell_count)
        return RBC_NATIVE_NULL_POINTER;
    uint8_t *initial_state = (uint8_t *)calloc(cell_count, 1);
    uint8_t *persistent_state = (uint8_t *)malloc(cell_count);
    uint8_t *metadata_state = NULL;
    uint8_t *page_state = NULL;
    int page_enabled = config->memory_page_count != 0;
    size_t selected_page = 0;
    if (!initial_state || !persistent_state) {
        free(initial_state);
        free(persistent_state);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }
    if (page_enabled) {
        if (!config->memory_page_selected_cells ||
            !config->memory_page_requested_cells ||
            !config->memory_page_request_event_cells ||
            !config->memory_page_authorized_cells ||
            !config->memory_page_committed_selected_cells ||
            config->memory_page_count > 100 ||
            config->memory_page_metadata_slot < 0 ||
            (int64_t)slot + (int64_t)config->memory_page_count - 1 > INT32_MAX ||
            config->memory_page_metadata_slot >= INT32_MAX) {
            free(initial_state);
            free(persistent_state);
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
        if (config->memory_page_select_route >= cell_count) {
            free(initial_state);
            free(persistent_state);
            free(metadata_state);
            free(page_state);
            return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
        }
        for (size_t page = 0; page < config->memory_page_count; ++page) {
            if ((size_t)config->memory_page_selected_cells[page] >= cell_count) {
                free(initial_state);
                free(persistent_state);
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
            }
            if ((size_t)config->memory_page_requested_cells[page] >= cell_count) {
                free(initial_state);
                free(persistent_state);
                free(metadata_state);
                free(page_state);
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
            }
            if ((size_t)config->memory_page_request_event_cells[page] >= cell_count) {
                free(initial_state);
                free(persistent_state);
                free(metadata_state);
                free(page_state);
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
            }
            if ((size_t)config->memory_page_authorized_cells[page] >= cell_count) {
                free(initial_state);
                free(persistent_state);
                free(metadata_state);
                free(page_state);
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
            }
            if ((size_t)config->memory_page_committed_selected_cells[page] >= cell_count) {
                free(initial_state);
                free(persistent_state);
                free(metadata_state);
                free(page_state);
                return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
            }
        }
        metadata_state = (uint8_t *)calloc(cell_count, 1);
        page_state = (uint8_t *)malloc(cell_count);
        if (!metadata_state || !page_state) {
            free(initial_state);
            free(persistent_state);
            free(metadata_state);
            free(page_state);
            return RBC_NATIVE_ALLOCATION_FAILURE;
        }
    }

    void *transaction = NULL;
    int status = rbc_state_txn_open(database_path, &transaction);
    if (status != RBC_NATIVE_OK) goto cleanup;

    size_t stored_length = 0, stored_owners = 0, stored_cells = 0;
    int exists = 0;
    int metadata_exists = 0;
    if (page_enabled) {
        status = rbc_state_txn_load(
            transaction, config->memory_page_metadata_slot, metadata_state,
            cell_count, &stored_length, &stored_owners, &stored_cells,
            &metadata_exists);
        if (status != RBC_NATIVE_OK) goto cleanup;
        if (metadata_exists) {
            int recognized_layout = stored_cells == cell_count;
                for (size_t index = 0; index < 12; ++index) {
                if (stored_cells == config->accepted_legacy_cell_counts[index] &&
                    stored_length == stored_cells && stored_cells < cell_count)
                    recognized_layout = 1;
            }
            if (stored_owners != owner_count || stored_length != stored_cells ||
                !recognized_layout) {
                status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
                goto cleanup;
            }
            for (size_t page = 0; page < config->memory_page_count; ++page) {
                if (metadata_state[config->memory_page_selected_cells[page]]) {
                    if (exists) {
                        status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
                        goto cleanup;
                    }
                    selected_page = page;
                    exists = 1;
                }
            }
            if (exists > 1) {
                status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
                goto cleanup;
            }
        }
        int page_exists = 0;
        status = rbc_state_txn_load(
            transaction, slot + (int)selected_page, initial_state,
            cell_count, &stored_length, &stored_owners, &stored_cells,
            &page_exists);
        if (status != RBC_NATIVE_OK) goto cleanup;
        if (page_exists) {
            int recognized_layout = stored_cells == cell_count;
                for (size_t index = 0; index < 12; ++index) {
                if (stored_cells == config->accepted_legacy_cell_counts[index] &&
                    stored_length == stored_cells && stored_cells < cell_count)
                    recognized_layout = 1;
            }
            if (stored_owners != owner_count || stored_length != stored_cells ||
                !recognized_layout) {
                status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
                goto cleanup;
            }
        }
        /* Existing slot `slot` is the page-zero migration source. Once the
         * metadata row exists, each page has its own opaque state row. */
        memcpy(page_state, initial_state, cell_count);
        memcpy(initial_state, page_state, cell_count);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            initial_state[config->memory_page_selected_cells[page]] =
                (page == selected_page);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            initial_state[config->memory_page_requested_cells[page]] =
                metadata_state[config->memory_page_requested_cells[page]];
        for (size_t page = 0; page < config->memory_page_count; ++page)
            initial_state[config->memory_page_request_event_cells[page]] = 0;
        for (size_t page = 0; page < config->memory_page_count; ++page)
            initial_state[config->memory_page_authorized_cells[page]] =
                metadata_state[config->memory_page_authorized_cells[page]];
        for (size_t page = 0; page < config->memory_page_count; ++page)
            initial_state[config->memory_page_committed_selected_cells[page]] =
                metadata_state[config->memory_page_selected_cells[page]];
    } else {
        status = rbc_state_txn_load(transaction, slot, initial_state, cell_count,
                                    &stored_length, &stored_owners, &stored_cells,
                                    &exists);
        if (status != RBC_NATIVE_OK) goto cleanup;
        if (exists) {
            int recognized_append_only_layout = 0;
                for (size_t index = 0; index < 12; ++index) {
                if (stored_cells == config->accepted_legacy_cell_counts[index] &&
                    stored_length == stored_cells && stored_cells < cell_count) {
                    recognized_append_only_layout = 1;
                    break;
                }
            }
            if (stored_owners != owner_count || stored_length != stored_cells ||
                (stored_cells != cell_count && !recognized_append_only_layout)) {
                status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
                goto cleanup;
            }
        }
    }

    status = rbc_sparse_run_binarybot_interaction(
        cell_count, input_count, command_byte_count, command_ascii_bytes,
        config, thresholds, recurrent_offsets, recurrent_sources,
        recurrent_weights, input_offsets, input_sources, input_weights,
        reverse_offsets, reverse_targets, initial_state, persistent_state,
        response_bytes, response_length);
    if (status != RBC_NATIVE_OK) goto cleanup;

    if (page_enabled) {
        /* A normal interaction may re-arm a transient request rail without
         * emitting a new page-selection pulse. In that case preserve the
         * recurrently persisted page address; only a one-hot signal produced
         * by the current RBC execution may change it. */
        size_t next_page = selected_page;
        int selected_count = 0;
        for (size_t page = 0; page < config->memory_page_count; ++page) {
            if (persistent_state[config->memory_page_selected_cells[page]]) {
                next_page = page;
                ++selected_count;
            }
        }
        if (selected_count > 1) {
            status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
            goto cleanup;
        }
        memcpy(page_state, persistent_state, cell_count);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            page_state[config->memory_page_selected_cells[page]] =
                (page == selected_page);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            page_state[config->memory_page_request_event_cells[page]] = 0;
        int page_selection_command =
            persistent_state[config->memory_page_select_route] != 0;
        for (size_t page = 0; page < config->memory_page_count; ++page)
            page_state[config->memory_page_authorized_cells[page]] =
                page_selection_command
                    ? persistent_state[config->memory_page_requested_cells[page]]
                    : initial_state[config->memory_page_authorized_cells[page]];
        for (size_t page = 0; page < config->memory_page_count; ++page)
            persistent_state[config->memory_page_committed_selected_cells[page]] =
                (page == next_page);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            page_state[config->memory_page_committed_selected_cells[page]] =
                (page == next_page);
        status = rbc_state_txn_save(
            transaction, slot + (int)selected_page, owner_count, cell_count,
            page_state, cell_count);
        if (status != RBC_NATIVE_OK) goto cleanup;
        memset(metadata_state, 0, cell_count);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            metadata_state[config->memory_page_selected_cells[page]] =
                (page == next_page);
        for (size_t page = 0; page < config->memory_page_count; ++page)
            metadata_state[config->memory_page_authorized_cells[page]] =
                page_selection_command
                    ? persistent_state[config->memory_page_requested_cells[page]]
                    : initial_state[config->memory_page_authorized_cells[page]];
        status = rbc_state_txn_save(
            transaction, config->memory_page_metadata_slot, owner_count,
            cell_count, metadata_state, cell_count);
        if (status != RBC_NATIVE_OK) goto cleanup;
    } else {
        status = rbc_state_txn_save(transaction, slot, owner_count, cell_count,
                                    persistent_state, cell_count);
        if (status != RBC_NATIVE_OK) goto cleanup;
    }

    status = rbc_state_txn_commit(transaction);
    transaction = NULL; /* commit consumes the transaction even on failure */
    if (status == RBC_NATIVE_OK)
        memcpy(persistent_state_out, persistent_state, cell_count);

cleanup:
    if (transaction) rbc_state_txn_rollback(transaction);
    free(initial_state);
    free(persistent_state);
    free(metadata_state);
    free(page_state);
    return status;
}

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
) {
    if (!database_path || !config || !thresholds || !recurrent_offsets ||
        !input_offsets || !cell_count || !input_count ||
        (byte_count && !ascii_bytes))
        return RBC_NATIVE_NULL_POINTER;
    if (append != 0 && append != 1) return RBC_NATIVE_SOURCE_OUT_OF_RANGE;
    uint8_t *initial_state = (uint8_t *)calloc(cell_count, 1);
    uint8_t *persistent_state = (uint8_t *)malloc(cell_count);
    uint8_t *idle_inputs = (uint8_t *)calloc(input_count, 1);
    if (!initial_state || !persistent_state || !idle_inputs) {
        free(initial_state);
        free(persistent_state);
        free(idle_inputs);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }

    void *transaction = NULL;
    int status = rbc_state_txn_open(database_path, &transaction);
    if (status != RBC_NATIVE_OK) goto cleanup;

    size_t stored_length = 0, stored_owners = 0, stored_cells = 0;
    int exists = 0;
    status = rbc_state_txn_load(transaction, slot, initial_state, cell_count,
                                &stored_length, &stored_owners, &stored_cells,
                                &exists);
    if (status != RBC_NATIVE_OK) goto cleanup;
    if (exists) {
        int recognized_append_only_layout = 0;
            for (size_t index = 0; index < 12; ++index) {
            if (stored_cells == config->accepted_legacy_cell_counts[index] &&
                stored_length == stored_cells && stored_cells < cell_count) {
                recognized_append_only_layout = 1;
                break;
            }
        }
        if (stored_owners != owner_count || stored_length != stored_cells ||
            (stored_cells != cell_count && !recognized_append_only_layout)) {
            status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
            goto cleanup;
        }
    }

    status = rbc_sparse_stream_write_ascii(
        cell_count, input_count, config->append_maximum_ascii_bytes,
        config->stream_reset_input, config->stream_append_input,
        config->stream_replace_input, config->stream_write_input,
        config->stream_end_input, append, config->stream_code_inputs,
        config->stream_ready_cell, config->stream_overflow_cell,
        config->stream_end_valid_cell, ascii_bytes, byte_count, idle_inputs,
        thresholds, recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, initial_state, persistent_state);
    if (status != RBC_NATIVE_OK) goto cleanup;

    status = rbc_state_txn_save(transaction, slot, owner_count, cell_count,
                                persistent_state, cell_count);
    if (status != RBC_NATIVE_OK) goto cleanup;
    status = rbc_state_txn_commit(transaction);
    transaction = NULL;

cleanup:
    if (transaction) rbc_state_txn_rollback(transaction);
    free(initial_state);
    free(persistent_state);
    free(idle_inputs);
    return status;
}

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
) {
    if (!database_path || !config || !thresholds || !recurrent_offsets ||
        !input_offsets || !persistent_state_out || !response_bytes ||
        !response_length || !cell_count || !input_count ||
        !config->stream_ascii_output_bit_cells)
        return RBC_NATIVE_NULL_POINTER;
    if (cell_count > SIZE_MAX / 8 || input_count > SIZE_MAX / 8 ||
        config->stream_ascii_reset_input >= input_count ||
        config->stream_read_all_input >= input_count ||
        config->stream_operation_count == 0 || config->response_capacity == 0)
        return RBC_NATIVE_SOURCE_OUT_OF_RANGE;

    uint8_t *initial_state = (uint8_t *)calloc(cell_count, 1);
    uint8_t *persistent_state = (uint8_t *)malloc(cell_count);
    uint8_t *legacy_state = (uint8_t *)calloc(cell_count, 1);
    uint8_t *idle_inputs = (uint8_t *)calloc(input_count, 1);
    uint8_t *setup_frames = (uint8_t *)calloc(8 * input_count, 1);
    uint8_t *rearm_frames = (uint8_t *)calloc(3 * input_count, 1);
    if (!initial_state || !persistent_state || !legacy_state || !idle_inputs ||
        !setup_frames || !rearm_frames) {
        free(initial_state); free(persistent_state); free(legacy_state);
        free(idle_inputs);
        free(setup_frames); free(rearm_frames);
        return RBC_NATIVE_ALLOCATION_FAILURE;
    }

    void *transaction = NULL;
    int status = rbc_state_txn_open(database_path, &transaction);
    if (status != RBC_NATIVE_OK) goto recall_cleanup;

    size_t stored_length = 0, stored_owners = 0, stored_cells = 0;
    int exists = 0;
    status = rbc_state_txn_load(transaction, slot, initial_state, cell_count,
                                &stored_length, &stored_owners, &stored_cells,
                                &exists);
    if (status != RBC_NATIVE_OK) goto recall_cleanup;
    if (exists) {
        int recognized_append_only_layout = 0;
            for (size_t index = 0; index < 12; ++index) {
            if (stored_cells == config->accepted_legacy_cell_counts[index] &&
                stored_length == stored_cells && stored_cells < cell_count) {
                recognized_append_only_layout = 1;
                break;
            }
        }
        if (stored_owners != owner_count || stored_length != stored_cells ||
            (stored_cells != cell_count && !recognized_append_only_layout)) {
            status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
            goto recall_cleanup;
        }
    } else if (config->legacy_owner_local_to_current &&
               config->owner_unit_cell_count) {
        size_t legacy_length = 0, legacy_owners = 0, legacy_cells = 0;
        int legacy_exists = 0;
        status = rbc_state_txn_load(
            transaction, config->legacy_state_slot, legacy_state, cell_count,
            &legacy_length, &legacy_owners, &legacy_cells, &legacy_exists);
        if (status != RBC_NATIVE_OK) goto recall_cleanup;
        if (legacy_exists) {
            if (owner_count > (SIZE_MAX - 21) / 44 ||
                owner_count > SIZE_MAX / config->owner_unit_cell_count ||
                config->legacy_owner_state_offset > legacy_cells ||
                config->current_owner_state_offset > cell_count ||
                owner_count * config->owner_unit_cell_count >
                    legacy_cells - config->legacy_owner_state_offset ||
                owner_count * config->owner_unit_cell_count >
                    cell_count - config->current_owner_state_offset ||
                legacy_owners != owner_count ||
                legacy_length != legacy_cells || legacy_cells != 44 * owner_count + 21) {
                status = RBC_NATIVE_STATE_INTEGRITY_ERROR;
                goto recall_cleanup;
            }
            for (size_t local = 0; local < config->owner_unit_cell_count; ++local) {
                if ((size_t)config->legacy_owner_local_to_current[local] >=
                    config->owner_unit_cell_count) {
                    status = RBC_NATIVE_SOURCE_OUT_OF_RANGE;
                    goto recall_cleanup;
                }
            }
            for (size_t owner = 0; owner < owner_count; ++owner) {
                size_t old_base = config->legacy_owner_state_offset +
                                  owner * config->owner_unit_cell_count;
                size_t new_base = config->current_owner_state_offset +
                                  owner * config->owner_unit_cell_count;
                for (size_t old_local = 0;
                     old_local < config->owner_unit_cell_count; ++old_local) {
                    size_t new_local =
                        (size_t)config->legacy_owner_local_to_current[old_local];
                    initial_state[new_base + new_local] =
                        legacy_state[old_base + old_local];
                }
            }
        }
    }

    /* Preserve the exact old Python frame sequence: two RESET pulses and an
     * idle frame, followed by ASCII_RESET, READ_ALL, then three idle frames. */
    setup_frames[config->stream_reset_input] = 1;
    setup_frames[input_count + config->stream_reset_input] = 1;
    setup_frames[3 * input_count + config->stream_ascii_reset_input] = 1;
    setup_frames[4 * input_count + config->stream_read_all_input] = 1;
    status = rbc_sparse_run_final(
        cell_count, input_count, 8, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, initial_state, setup_frames, persistent_state);
    if (status != RBC_NATIVE_OK) goto recall_cleanup;

    if (!persistent_state[config->stream_request_cell]) {
        status = RBC_NATIVE_TICK_LIMIT;
        goto recall_cleanup;
    }
    status = rbc_sparse_run_recurrent_response_with_idle(
        cell_count, input_count, config->stream_request_cell,
        config->operation_done_cell, config->stream_event_cell,
        config->stream_valid_cell, config->stream_done_cell,
        config->stream_ascii_output_bit_cells,
        config->stream_operation_count, config->stream_max_settle_ticks,
        config->operation_max_ticks, 0, NULL, NULL, thresholds,
        recurrent_offsets, recurrent_sources, recurrent_weights,
        input_offsets, input_sources, input_weights, reverse_offsets,
        reverse_targets, persistent_state, idle_inputs, initial_state,
        response_bytes, config->response_capacity, response_length);
    if (status != RBC_NATIVE_OK) goto recall_cleanup;

    rearm_frames[config->stream_reset_input] = 1;
    rearm_frames[input_count + config->stream_reset_input] = 1;
    status = rbc_sparse_run_final(
        cell_count, input_count, 3, thresholds, recurrent_offsets,
        recurrent_sources, recurrent_weights, input_offsets, input_sources,
        input_weights, initial_state, rearm_frames, persistent_state);
    if (status != RBC_NATIVE_OK) goto recall_cleanup;

    status = rbc_state_txn_save(transaction, slot, owner_count, cell_count,
                                persistent_state, cell_count);
    if (status != RBC_NATIVE_OK) goto recall_cleanup;
    status = rbc_state_txn_commit(transaction);
    transaction = NULL;
    if (status == RBC_NATIVE_OK)
        memcpy(persistent_state_out, persistent_state, cell_count);

recall_cleanup:
    if (transaction) rbc_state_txn_rollback(transaction);
    free(initial_state); free(persistent_state); free(legacy_state);
    free(idle_inputs);
    free(setup_frames); free(rearm_frames);
    return status;
}

/* Exact executor for N independent copies of one recurrent component. */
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
) {
    if (!owner_count || !cell_count || !input_count || !thresholds ||
        !recurrent_offsets || !input_offsets || !state || !owner_inputs ||
        !next_state || (recurrent_offsets[cell_count] &&
        (!recurrent_sources || !recurrent_weights)) ||
        (input_offsets[cell_count] && (!input_sources || !input_weights))) {
        return 1;
    }
    for (size_t owner = 0; owner < owner_count; ++owner) {
        const size_t base = owner * cell_count;
        const size_t input_base = owner * input_count;
        for (size_t j = 0; j < cell_count; ++j) {
            if (state[base + j] > 1) return 2;
        }
        for (size_t j = 0; j < input_count; ++j) {
            if (owner_inputs[input_base + j] > 1) return 2;
        }
    }

    for (size_t owner = 0; owner < owner_count; ++owner) {
        const size_t base = owner * cell_count;
        const size_t input_base = owner * input_count;
        for (size_t target = 0; target < cell_count; ++target) {
            int64_t score = 0;
            for (size_t edge = recurrent_offsets[target];
                 edge < recurrent_offsets[target + 1]; ++edge) {
                uint32_t source = recurrent_sources[edge];
                if ((size_t)source >= cell_count) return 3;
                score += (int64_t)recurrent_weights[edge] * state[base + source];
            }
            for (size_t edge = input_offsets[target];
                 edge < input_offsets[target + 1]; ++edge) {
                uint32_t source = input_sources[edge];
                if ((size_t)source >= input_count) return 3;
                score += (int64_t)input_weights[edge] * owner_inputs[input_base + source];
            }
            next_state[base + target] = (uint8_t)(score > thresholds[target]);
        }
    }
    return 0;
}
