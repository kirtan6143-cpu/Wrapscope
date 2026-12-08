/* Routine table types and the shared state the routines under test read. */
#ifndef WS_ROUTINES_H
#define WS_ROUTINES_H
#include <stdint.h>

/* The simulated hardware counter that timeout routines read as "now".
 * Holds a value in 0 .. mask (16-, 24- or 32-bit counter). */
extern volatile uint32_t ws_counter;

/* The simulated 64-bit time that read64 routines read as two 32-bit halves. */
extern volatile uint32_t ws_time_lo;
extern volatile uint32_t ws_time_hi;

typedef enum { WS_API_TIMEOUT = 0, WS_API_READ64 = 1 } ws_api_t;
typedef enum { WS_UP = 0, WS_DOWN = 1 } ws_dir_t;

typedef int      (*ws_timeout_fn)(uint32_t start, uint32_t timeout);
typedef uint64_t (*ws_read64_fn)(void);

typedef struct {
    uint32_t      id;
    ws_api_t      api;
    uint32_t      mask;     /* counter width as a bit mask, e.g. 0xFFFF */
    ws_dir_t      dir;
    ws_timeout_fn timeout_fn;
    ws_read64_fn  read64_fn;
} ws_routine_t;

#endif
