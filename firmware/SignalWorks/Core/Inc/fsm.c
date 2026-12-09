#include "fsm.h"

static RecorderState_t currentState;

void FSM_Init(void) {
    currentState = STATE_IDLE;
}

RecorderState_t FSM_GetState(void) {
    return currentState;
}

void FSM_Update(RecorderInputs_t *inputs) {
    if (inputs->systemError && currentState != STATE_ERROR) {
        currentState = STATE_ERROR;
        return;
    }
    switch (currentState) {
        case STATE_IDLE:
            if (inputs->startBtnPressed) {
                inputs->startBtnPressed = false;
                currentState = STATE_RECORDING;
            }
            break;
        case STATE_RECORDING:
            if (inputs->captureComplete) {
                inputs->captureComplete = false;
                currentState = STATE_READY;
            }
            break;
        case STATE_READY:
            if (inputs->exportBtnPressed) {
                inputs->exportBtnPressed = false;
                currentState = STATE_EXPORTING;
            } else if (inputs->startBtnPressed) {
                inputs->startBtnPressed = false;
                currentState = STATE_RECORDING;
            }
            break;
        case STATE_EXPORTING:
            if (inputs->exportComplete) {
                inputs->exportComplete = false;
                currentState = STATE_READY;
            }
            break;
        case STATE_ERROR:
            if (inputs->resetBtnPressed) {
                inputs->resetBtnPressed = false;
                inputs->systemError = false;
                currentState = STATE_IDLE;
            }
            break;
        default:
            currentState = STATE_IDLE;
            break;
    }
}
