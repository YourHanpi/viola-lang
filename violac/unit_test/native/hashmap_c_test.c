/* Deterministic white-box tests for the hashmap C helper.
   Compiled only by test_hashmap_c_helper.py; this deliberately includes the
   implementation so the test key and entropy-provider seams remain private. */
#include "../../../viola_libs/viola/util/hashmap.c"

#include <string.h>

#if !defined(_WIN32)
#include <pthread.h>
#endif

#define TEST_CHECK(condition, message) do { \
    if (!(condition)) { \
        fprintf(stderr, "FAIL: %s\n", (message)); \
        return 0; \
    } \
} while (0)

typedef struct FakeRandom {
    const unsigned char (*chunks)[VIOLA_HASHMAP_SIPHASH_KEY_SIZE];
    size_t count;
    size_t next;
} FakeRandom;

static FakeRandom *active_fake_random;

static int fake_random_bytes(unsigned char *buffer, size_t length) {
    FakeRandom *fake = active_fake_random;
    if (fake == NULL || length != VIOLA_HASHMAP_SIPHASH_KEY_SIZE
            || fake->next >= fake->count) {
        return 0;
    }
    memcpy(buffer, fake->chunks[fake->next], length);
    ++fake->next;
    return 1;
}

static size_t zero_random_calls;

static int always_zero_random_bytes(unsigned char *buffer, size_t length) {
    memset(buffer, 0, length);
    ++zero_random_calls;
    return 1;
}

static int failed_random_bytes(unsigned char *buffer, size_t length) {
    (void)buffer;
    (void)length;
    return 0;
}

static int test_siphash_reference_vectors(void) {
    const ViolaSipHashKey reference_key = {
        UINT64_C(0x0706050403020100), UINT64_C(0x0f0e0d0c0b0a0908)
    };
    const viola$lang$uint16 a[] = {0x0061};
    const viola$lang$uint16 abcd[] = {0x0061, 0x0062, 0x0063, 0x0064};
    const viola$lang$uint16 abcde[] = {0x0061, 0x0062, 0x0063, 0x0064, 0x0065};

    TEST_CHECK(siphash24_utf16le(NULL, 0, &reference_key)
                   == UINT64_C(0x726fdb47dd0e0e31),
               "SipHash empty input reference vector");
    TEST_CHECK(siphash24_utf16le(a, 1, &reference_key)
                   == UINT64_C(0xbfe40170b993de01),
               "SipHash partial block reference vector");
    TEST_CHECK(siphash24_utf16le(abcd, 4, &reference_key)
                   == UINT64_C(0x87269251a297d87f),
               "SipHash full block reference vector");
    TEST_CHECK(siphash24_utf16le(abcde, 5, &reference_key)
                   == UINT64_C(0x02ee3c08bcad357b),
               "SipHash full block plus tail reference vector");
    return 1;
}

static int test_key_rejection_and_source_failure(void) {
    unsigned char candidates[5][VIOLA_HASHMAP_SIPHASH_KEY_SIZE];
    unsigned int i;
    FakeRandom fake;
    ViolaSipHashKey key = {UINT64_C(0x1234), UINT64_C(0x5678)};

    memset(candidates[0], 0, sizeof(candidates[0]));
    memset(candidates[1], 0xff, sizeof(candidates[1]));
    memset(candidates[2], 0, sizeof(candidates[2]));
    for (i = 8; i < VIOLA_HASHMAP_SIPHASH_KEY_SIZE; ++i) {
        candidates[2][i] = (unsigned char)i;
    }
    for (i = 0; i < 8; ++i) {
        candidates[3][i] = (unsigned char)(i + 1U);
        candidates[3][i + 8U] = 0xff;
    }
    for (i = 0; i < VIOLA_HASHMAP_SIPHASH_KEY_SIZE; ++i) {
        candidates[4][i] = (unsigned char)i;
    }

    fake.chunks = candidates;
    fake.count = sizeof(candidates) / sizeof(candidates[0]);
    fake.next = 0;
    active_fake_random = &fake;
    TEST_CHECK(generate_siphash_key(&key, fake_random_bytes),
               "reject degenerate keys and accept the next valid key");
    active_fake_random = NULL;
    TEST_CHECK(fake.next == 5, "all four degenerate boundary keys were retried");
    TEST_CHECK(key.k0 == UINT64_C(0x0706050403020100)
                   && key.k1 == UINT64_C(0x0f0e0d0c0b0a0908),
               "accepted key bytes are decoded in a host-independent order");
    TEST_CHECK(siphash_key_is_usable(&key), "accepted key passes boundary validation");

    key.k0 = UINT64_C(0x1234);
    key.k1 = UINT64_C(0x5678);
    TEST_CHECK(!generate_siphash_key(&key, failed_random_bytes),
               "entropy source failure is reported");
    TEST_CHECK(key.k0 == UINT64_C(0x1234) && key.k1 == UINT64_C(0x5678),
               "failed generation does not publish a partial key");

    zero_random_calls = 0;
    TEST_CHECK(!generate_siphash_key(&key, always_zero_random_bytes),
               "repeated degenerate entropy fails instead of hanging");
    TEST_CHECK(zero_random_calls == VIOLA_HASHMAP_KEY_GENERATION_ATTEMPTS,
               "degenerate-key retries are bounded");
    return 1;
}

typedef struct HashThread {
    viola$lang$string *value;
    viola$lang$uint64 hash;
} HashThread;

#if defined(_WIN32)
static DWORD WINAPI hash_thread_main(LPVOID parameter) {
    HashThread *state = (HashThread *)parameter;
    viola$util$hashmap$hashString(state->value, &state->hash, NULL);
    return 0;
}
#else
static void *hash_thread_main(void *parameter) {
    HashThread *state = (HashThread *)parameter;
    viola$util$hashmap$hashString(state->value, &state->hash, NULL);
    return NULL;
}
#endif

static int test_runtime_key_is_once_initialized_and_thread_safe(void) {
    enum { THREAD_COUNT = 12 };
    const viola$lang$uint16 units[] = {0x0068, 0x0061, 0xd800, 0x0073, 0x0068};
    viola$lang$string value = {0};
    HashThread states[THREAD_COUNT];
    viola$lang$uint64 expected;
    unsigned int i;

    value.length = sizeof(units) / sizeof(units[0]);
    value.data = (viola$lang$uint16 *)units;

#if defined(_WIN32)
    {
        HANDLE threads[THREAD_COUNT];
        for (i = 0; i < THREAD_COUNT; ++i) {
            states[i].value = &value;
            states[i].hash = 0;
            threads[i] = CreateThread(NULL, 0, hash_thread_main, &states[i], 0, NULL);
            if (threads[i] == NULL) {
                unsigned int j;
                if (i > 0) {
                    (void)WaitForMultipleObjects(i, threads, TRUE, INFINITE);
                }
                for (j = 0; j < i; ++j) {
                    (void)CloseHandle(threads[j]);
                }
                return 0;
            }
        }
        if (WaitForMultipleObjects(THREAD_COUNT, threads, TRUE, INFINITE)
                == WAIT_FAILED) {
            for (i = 0; i < THREAD_COUNT; ++i) {
                (void)CloseHandle(threads[i]);
            }
            return 0;
        }
        for (i = 0; i < THREAD_COUNT; ++i) {
            (void)CloseHandle(threads[i]);
        }
    }
#else
    {
        pthread_t threads[THREAD_COUNT];
        unsigned int created = 0;
        for (i = 0; i < THREAD_COUNT; ++i) {
            states[i].value = &value;
            states[i].hash = 0;
            if (pthread_create(&threads[i], NULL, hash_thread_main, &states[i]) != 0) {
                unsigned int j;
                for (j = 0; j < created; ++j) {
                    (void)pthread_join(threads[j], NULL);
                }
                return 0;
            }
            ++created;
        }
        for (i = 0; i < THREAD_COUNT; ++i) {
            if (pthread_join(threads[i], NULL) != 0) {
                return 0;
            }
        }
    }
#endif

    expected = states[0].hash;
    for (i = 1; i < THREAD_COUNT; ++i) {
        TEST_CHECK(states[i].hash == expected,
                   "concurrent first calls observe one process key");
    }
    TEST_CHECK(siphash_key_is_usable(&viola_hashmap_process_key),
               "runtime key is initialized and excludes degenerate halves");

    {
        viola$lang$uint64 repeated;
        viola$util$hashmap$hashString(&value, &repeated, NULL);
        TEST_CHECK(repeated == expected, "string hash remains stable within the process");
    }
    return 1;
}

int main(void) {
    if (!test_siphash_reference_vectors()
            || !test_key_rejection_and_source_failure()
            || !test_runtime_key_is_once_initialized_and_thread_safe()) {
        return 1;
    }
    puts("hashmap C helper tests: PASS");
    return 0;
}
