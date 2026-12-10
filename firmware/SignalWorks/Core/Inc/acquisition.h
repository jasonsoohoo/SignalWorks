#ifndef ACQUISITION_H_
#define ACQUISITION_H_

#include <stdbool.h>
#include <stdint.h>

#define ACQUISITION_RATE 8000U
#define ACQUISITION_SAMPLES 24000U
#define ACQUISITION_BUFFER_SAMPLES 256U

typedef enum {
    ACQUISITION_IDLE,
    ACQUISITION_RUNNING,
    ACQUISITION_DRAINING,
    ACQUISITION_COMPLETE,
    ACQUISITION_OVERRUN,
    ACQUISITION_ERROR
} AcquisitionStatus;

typedef struct {
    const uint16_t *samples;
    uint32_t sequence;
    uint16_t count;
} AcquisitionBuffer;

bool Acquisition_Start(void);
bool Acquisition_Stop(void);
AcquisitionStatus Acquisition_GetStatus(void);
bool Acquisition_TakeBuffer(AcquisitionBuffer *buffer);
bool Acquisition_ReleaseBuffer(void);

#endif
