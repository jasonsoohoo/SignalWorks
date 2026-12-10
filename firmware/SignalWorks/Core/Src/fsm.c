#include "fsm.h"

static RecorderState_t currentState;

void FSM_Init(void) {
    currentState = STATE_IDLE;
}

RecorderState_t FSM_GetState(void) {
    return currentState;
}

void FSM_Update(RecorderInputs_t *inputs) {
    if (inputs == NULL) {
        return;
    }

    bool startBtnPressed  = inputs->startBtnPressed;
    bool prepComplete     = inputs->prepComplete;
    bool captureComplete  = inputs->captureComplete;
    bool finalizeComplete = inputs->finalizeComplete;
    bool exportBtnPressed = inputs->exportBtnPressed;
    bool exportComplete   = inputs->exportComplete;
    bool resetBtnPressed  = inputs->resetBtnPressed;
    inputs->startBtnPressed  = false;
    inputs->prepComplete     = false;
    inputs->captureComplete  = false;
    inputs->finalizeComplete = false;
    inputs->exportBtnPressed = false;
    inputs->exportComplete   = false;
    inputs->resetBtnPressed  = false;
    if (inputs->hardwareFault) {
        currentState = STATE_ERROR;
        return;
    }

    if (resetBtnPressed && currentState == STATE_ERROR) {
        inputs->systemError = false;
        currentState = STATE_IDLE;
        return;
    }

    if (inputs->systemError) {
        currentState = STATE_ERROR;
        return;
    }

    if (resetBtnPressed) {
        currentState = STATE_IDLE;
        return;
    }

    switch (currentState) {
        case STATE_IDLE:
            if (startBtnPressed) {
                currentState = STATE_PREPARING;
            } else if (exportBtnPressed) {
                currentState = STATE_EXPORTING;
            }
            break;

        case STATE_PREPARING:
            if (prepComplete) {
                currentState = STATE_READY;
            }
            break;

        case STATE_READY:
            if (startBtnPressed) {
                currentState = STATE_RECORDING;
            }
            break;

        case STATE_RECORDING:
            if (captureComplete) {
                currentState = STATE_FINALIZING;
            }
            break;

        case STATE_FINALIZING:
            if (finalizeComplete) {
                currentState = STATE_COMPLETE;
            }
            break;

        case STATE_COMPLETE:
            if (startBtnPressed) {
                currentState = STATE_PREPARING;
            } else if (exportBtnPressed) {
                currentState = STATE_EXPORTING;
            }
            break;

        case STATE_EXPORTING:
            if (exportComplete) {
                currentState = STATE_COMPLETE;
            }
            break;

        case STATE_ERROR:
            break;

        default:
            currentState = STATE_IDLE;
            break;
    }
}
