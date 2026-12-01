/* -*- coding: utf-8 -*-
 * SipHash-2-4 helper for viola.util.hashmap string keys.
 *
 * The byte stream is the string's UTF-16LE code-unit representation, matching Viola
 * string equality and preserving lone surrogates. One OS-generated key is shared by
 * all calls in this process; initialization is lazy and synchronized.
 */
/* Direct source-only builds define this before runtime.h; repository build manifests
   also pass -D_GNU_SOURCE because they force-include runtime.h before source text. */
#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE 1
#endif
#include "runtime.h"

#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#include <windows.h>
#include <bcrypt.h>
#else
#include <fcntl.h>
#include <pthread.h>
#include <sys/types.h>
#include <unistd.h>
#if defined(__linux__)
#include <sys/random.h>
#endif
#endif

#define VIOLA_HASHMAP_SIPHASH_KEY_SIZE 16U
#define VIOLA_HASHMAP_KEY_GENERATION_ATTEMPTS 8U

typedef struct ViolaSipHashKey {
    uint64_t k0;
    uint64_t k1;
} ViolaSipHashKey;

typedef int (*ViolaRandomBytesFn)(unsigned char *buffer, size_t length);

static ViolaSipHashKey viola_hashmap_process_key;

#if defined(_WIN32)
static INIT_ONCE viola_hashmap_key_once = INIT_ONCE_STATIC_INIT;
#else
static pthread_once_t viola_hashmap_key_once = PTHREAD_ONCE_INIT;
static int viola_hashmap_key_ready = 0;
#endif

static uint64_t load_little_endian_64(const unsigned char *bytes) {
    uint64_t value = 0;
    unsigned int i;
    for (i = 0; i < 8U; ++i) {
        value |= (uint64_t)bytes[i] << (8U * i);
    }
    return value;
}

/* Reject keys with a zero/all-one 64-bit half, not only the two 128-bit endpoints.
   The rejection probability for a uniform 128-bit source is negligible, while this
   excludes the obvious degenerate boundaries explicitly. */
static int siphash_key_is_usable(const ViolaSipHashKey *key) {
    return key->k0 != UINT64_C(0) && key->k0 != UINT64_MAX
        && key->k1 != UINT64_C(0) && key->k1 != UINT64_MAX;
}

/* Keep generation separate from the OS provider so rejection and source-failure
   behavior can be tested deterministically without exposing the process key. */
static int generate_siphash_key(ViolaSipHashKey *key, ViolaRandomBytesFn random_bytes) {
    unsigned char raw[VIOLA_HASHMAP_SIPHASH_KEY_SIZE];
    unsigned int attempt;

    if (key == NULL || random_bytes == NULL) {
        return 0;
    }
    for (attempt = 0; attempt < VIOLA_HASHMAP_KEY_GENERATION_ATTEMPTS; ++attempt) {
        ViolaSipHashKey candidate;
        if (!random_bytes(raw, sizeof(raw))) {
            return 0;
        }
        candidate.k0 = load_little_endian_64(raw);
        candidate.k1 = load_little_endian_64(raw + 8U);
        if (siphash_key_is_usable(&candidate)) {
            *key = candidate;
            return 1;
        }
    }
    return 0;
}

/* Obtain bytes only from an operating-system CSPRNG. There is intentionally no
   time/PID/rand fallback: callers fail closed if the platform source is unavailable. */
static int system_random_bytes(unsigned char *buffer, size_t length) {
    if (buffer == NULL) {
        return 0;
    }
#if defined(_WIN32)
    if (length > (size_t)ULONG_MAX) {
        return 0;
    }
    return BCryptGenRandom(NULL, (PUCHAR)buffer, (ULONG)length,
                           BCRYPT_USE_SYSTEM_PREFERRED_RNG) >= 0;
#elif defined(__linux__)
    {
        size_t offset = 0;
        while (offset < length) {
            ssize_t count = getrandom(buffer + offset, length - offset, 0);
            if (count < 0 && errno == EINTR) {
                continue;
            }
            if (count <= 0) {
                return 0;
            }
            offset += (size_t)count;
        }
        return 1;
    }
#else
    {
        int flags = O_RDONLY;
        int descriptor;
        size_t offset = 0;
#ifdef O_CLOEXEC
        flags |= O_CLOEXEC;
#endif
        descriptor = open("/dev/urandom", flags);
        if (descriptor < 0) {
            return 0;
        }
        while (offset < length) {
            ssize_t count = read(descriptor, buffer + offset, length - offset);
            if (count < 0 && errno == EINTR) {
                continue;
            }
            if (count <= 0) {
                (void)close(descriptor);
                return 0;
            }
            offset += (size_t)count;
        }
        (void)close(descriptor);
        return 1;
    }
#endif
}

static void hashmap_key_initialization_failed(void) {
    fputs("viola: hashmap: OS cryptographic random source failed; "
          "refusing to use a predictable SipHash key\n", stderr);
    (void)fflush(stderr);
    abort();
}

#if defined(_WIN32)
static BOOL CALLBACK initialize_process_siphash_key(PINIT_ONCE once,
                                                     PVOID parameter,
                                                     PVOID *context) {
    (void)once;
    (void)parameter;
    (void)context;
    return generate_siphash_key(&viola_hashmap_process_key,
                                system_random_bytes) ? TRUE : FALSE;
}

static const ViolaSipHashKey *get_process_siphash_key(void) {
    if (!InitOnceExecuteOnce(&viola_hashmap_key_once,
                             initialize_process_siphash_key, NULL, NULL)) {
        hashmap_key_initialization_failed();
    }
    return &viola_hashmap_process_key;
}
#else
static void initialize_process_siphash_key(void) {
    viola_hashmap_key_ready =
        generate_siphash_key(&viola_hashmap_process_key, system_random_bytes);
}

static const ViolaSipHashKey *get_process_siphash_key(void) {
    if (pthread_once(&viola_hashmap_key_once,
                     initialize_process_siphash_key) != 0
            || !viola_hashmap_key_ready) {
        hashmap_key_initialization_failed();
    }
    return &viola_hashmap_process_key;
}
#endif

static uint64_t rotate_left_64(uint64_t value, unsigned int shift) {
    return (value << shift) | (value >> (64U - shift));
}

#define VIOLA_SIPROUND() do { \
    v0 += v1; \
    v1 = rotate_left_64(v1, 13U); \
    v1 ^= v0; \
    v0 = rotate_left_64(v0, 32U); \
    v2 += v3; \
    v3 = rotate_left_64(v3, 16U); \
    v3 ^= v2; \
    v0 += v3; \
    v3 = rotate_left_64(v3, 21U); \
    v3 ^= v0; \
    v2 += v1; \
    v1 = rotate_left_64(v1, 17U); \
    v1 ^= v2; \
    v2 = rotate_left_64(v2, 32U); \
} while (0)

static uint64_t siphash24_utf16le(const viola$lang$uint16 *units, uint64_t length,
                                  const ViolaSipHashKey *key) {
    uint64_t v0 = UINT64_C(0x736f6d6570736575) ^ key->k0;
    uint64_t v1 = UINT64_C(0x646f72616e646f6d) ^ key->k1;
    uint64_t v2 = UINT64_C(0x6c7967656e657261) ^ key->k0;
    uint64_t v3 = UINT64_C(0x7465646279746573) ^ key->k1;
    uint64_t full_words = length / 4U;
    uint64_t word_index;
    uint64_t tail = ((length * 2U) & UINT64_C(0xff)) << 56U;
    uint64_t tail_units = length - full_words * 4U;
    uint64_t i;

    for (word_index = 0; word_index < full_words; ++word_index) {
        uint64_t offset = word_index * 4U;
        uint64_t message = (uint64_t)units[offset]
                         | ((uint64_t)units[offset + 1U] << 16U)
                         | ((uint64_t)units[offset + 2U] << 32U)
                         | ((uint64_t)units[offset + 3U] << 48U);
        v3 ^= message;
        VIOLA_SIPROUND();
        VIOLA_SIPROUND();
        v0 ^= message;
    }

    for (i = 0; i < tail_units; ++i) {
        tail |= (uint64_t)units[full_words * 4U + i] << (16U * i);
    }
    v3 ^= tail;
    VIOLA_SIPROUND();
    VIOLA_SIPROUND();
    v0 ^= tail;
    v2 ^= UINT64_C(0xff);
    VIOLA_SIPROUND();
    VIOLA_SIPROUND();
    VIOLA_SIPROUND();
    VIOLA_SIPROUND();
    return v0 ^ v1 ^ v2 ^ v3;
}

void viola$util$hashmap$hashString(viola$lang$string *value,
                                   viola$lang$uint64 *result,
                                   viola$threads$Listener *listener) {
    const ViolaSipHashKey *key = get_process_siphash_key();
    (void)listener;
    if (value == NULL || value->data == NULL) {
        *result = siphash24_utf16le(NULL, 0U, key);
        return;
    }
    *result = siphash24_utf16le(value->data, value->length, key);
}

#undef VIOLA_SIPROUND
