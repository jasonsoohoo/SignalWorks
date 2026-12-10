#include "controls.h"
#include "main.h"

#define DEBOUNCE_MS 25U
#define BLINK_MS 250U

typedef struct {
    uint32_t changedAt;
    bool rawPressed;
    bool stablePressed;
} Button;

static Button armButton;
static Button resetButton;
static RecorderState_t shownState;
static uint32_t stateSince;
static uint8_t lastLeds;

void Controls_Init(void)
{
    uint32_t now = HAL_GetTick();
    armButton = (Button){.changedAt = now, .stablePressed = true};
    resetButton = armButton;
    shownState = STATE_IDLE;
    stateSince = now;
}

static bool Pressed(Button *button, bool rawPressed, uint32_t now)
{
    if (rawPressed != button->rawPressed) {
        button->rawPressed = rawPressed;
        button->changedAt = now;
    }
    if (rawPressed != button->stablePressed && now - button->changedAt >= DEBOUNCE_MS) {
        button->stablePressed = rawPressed;
        return rawPressed;
    }
    return false;
}

static void UpdateLeds(RecorderState_t state, uint32_t now)
{
    if (state != shownState) {
        shownState = state;
        stateSince = now;
    }
    bool blinkOn = ((now - stateSince) / BLINK_MS & 1U) == 0U;
    bool ready = state == STATE_READY || (state == STATE_PREPARING && blinkOn);
    bool recording = state == STATE_RECORDING || state == STATE_FINALIZING;
    bool complete = state == STATE_COMPLETE || (state == STATE_EXPORTING && blinkOn);
    bool error = state == STATE_ERROR;
    uint8_t leds = ready | (recording << 1) | (complete << 2) | (error << 3);
    if (leds != lastLeds) {
        HAL_GPIO_WritePin(LED_READY_GPIO_Port, LED_READY_Pin, ready ? GPIO_PIN_SET : GPIO_PIN_RESET);
        HAL_GPIO_WritePin(LED_RECORDING_GPIO_Port, LED_RECORDING_Pin, recording ? GPIO_PIN_SET : GPIO_PIN_RESET);
        HAL_GPIO_WritePin(LED_COMPLETE_GPIO_Port, LED_COMPLETE_Pin, complete ? GPIO_PIN_SET : GPIO_PIN_RESET);
        HAL_GPIO_WritePin(LED_ERROR_GPIO_Port, LED_ERROR_Pin, error ? GPIO_PIN_SET : GPIO_PIN_RESET);
        lastLeds = leds;
    }
}

void Controls_Update(RecorderInputs_t *inputs)
{
    uint32_t now = HAL_GetTick();
    RecorderState_t state = FSM_GetState();
    bool arm = Pressed(&armButton,
                       HAL_GPIO_ReadPin(BTN_ARM_GPIO_Port, BTN_ARM_Pin) == GPIO_PIN_RESET, now);
    bool reset = Pressed(&resetButton,
                         HAL_GPIO_ReadPin(BTN_RESET_GPIO_Port, BTN_RESET_Pin) == GPIO_PIN_RESET, now);
    inputs->resetBtnPressed |= reset;
    if (inputs->resetBtnPressed) {
        inputs->startBtnPressed = false;
    } else if (state == STATE_IDLE || state == STATE_READY || state == STATE_COMPLETE) {
        inputs->startBtnPressed |= arm;
    }
    UpdateLeds(state, now);
}
