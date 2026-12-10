#ifndef FSM_H_
#define FSM_H_

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

typedef enum {
    STATE_IDLE,
    STATE_PREPARING,
    STATE_READY,
    STATE_RECORDING,
    STATE_FINALIZING,
    STATE_COMPLETE,
    STATE_EXPORTING,
    STATE_ERROR,
} RecorderState_t;

typedef struct {
    bool startBtnPressed;
    bool exportBtnPressed;
    bool resetBtnPressed;
    bool captureComplete;
    bool exportComplete;
    bool systemError;
    bool prepComplete;
    bool finalizeComplete;
    bool hardwareFault;
} RecorderInputs_t;

void FSM_Init(void);
void FSM_Update(RecorderInputs_t *inputs);
RecorderState_t FSM_GetState(void);

#endif
