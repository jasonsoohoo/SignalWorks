# SignalWorks

STM32 waveform acquisition and data logging project for CPE 185.

## Planned baseline

Capture one generated analog waveform at 8,000 samples/second for three seconds, store 24,000 samples in 16-bit fields (48,000 sample-data bytes) in external SPI flash, and export the recording to a computer for verification and plotting.

The proposed platform is the NUCLEO-F303K8 with timer-triggered ADC sampling, DMA, buffered storage writes, buttons, status LEDs, and a recording finite-state machine. Hardware connections and implementation details will be validated during setup.

## Current status

This repository contains the project backlog and starting documentation. Firmware implementation and hardware validation are tracked as issues; the presence of an issue does not mean its work is complete. The team has three members, and the backlog is intentionally unassigned pending a team decision.

## Start here

1. Review the scope in [#2](https://github.com/jasonsoohoo/SignalWorks/issues/2).
2. Verify collaboration access and set up each development environment.
3. Build the initial firmware and agree on module interfaces before integrating subsystems.
4. Pick a ready issue, assign an owner by team agreement, and create a small feature branch.
5. Open a pull request with the relevant issue reference, completion evidence, and any remaining limitations. Ask another member to review before merging.

Keep one main task active per person. Record blockers and the next step at the end of each work session.

## Issue backlog

Prerequisites below must be completed before full verification. Mock services and example capture files allow some work to begin in parallel. Links are ordinary issue references and checklists, not enforced GitHub blocking relationships.

| Plan ID | GitHub issue | Prerequisites |
| --- | --- | --- |
| SW-01 | [#2 Confirm project scope and success criteria](https://github.com/jasonsoohoo/SignalWorks/issues/2) | None |
| SW-02 | [#3 Set up repository access and collaboration workflow](https://github.com/jasonsoohoo/SignalWorks/issues/3) | [#2](https://github.com/jasonsoohoo/SignalWorks/issues/2) |
| SW-03 | [#4 Set up development environments](https://github.com/jasonsoohoo/SignalWorks/issues/4) | [#2](https://github.com/jasonsoohoo/SignalWorks/issues/2) |
| SW-04 | [#5 Create the project structure and initial firmware](https://github.com/jasonsoohoo/SignalWorks/issues/5) | [#3](https://github.com/jasonsoohoo/SignalWorks/issues/3), [#4](https://github.com/jasonsoohoo/SignalWorks/issues/4) |
| SW-05 | [#6 Define module interfaces and capture format](https://github.com/jasonsoohoo/SignalWorks/issues/6) | [#5](https://github.com/jasonsoohoo/SignalWorks/issues/5) |
| SW-06 | [#7 Inventory hardware and plan connections](https://github.com/jasonsoohoo/SignalWorks/issues/7) | [#2](https://github.com/jasonsoohoo/SignalWorks/issues/2) |
| SW-07 | [#8 Assemble and validate the hardware test setup](https://github.com/jasonsoohoo/SignalWorks/issues/8) | [#4](https://github.com/jasonsoohoo/SignalWorks/issues/4), [#7](https://github.com/jasonsoohoo/SignalWorks/issues/7) |
| SW-08 | [#9 Read and validate a single ADC input](https://github.com/jasonsoohoo/SignalWorks/issues/9) | [#5](https://github.com/jasonsoohoo/SignalWorks/issues/5), [#8](https://github.com/jasonsoohoo/SignalWorks/issues/8) |
| SW-09 | [#10 Implement timer-controlled sampling](https://github.com/jasonsoohoo/SignalWorks/issues/10) | [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6), [#9](https://github.com/jasonsoohoo/SignalWorks/issues/9) |
| SW-10 | [#11 Implement DMA capture into RAM](https://github.com/jasonsoohoo/SignalWorks/issues/11) | [#10](https://github.com/jasonsoohoo/SignalWorks/issues/10) |
| SW-11 | [#12 Implement sample buffering and overrun detection](https://github.com/jasonsoohoo/SignalWorks/issues/12) | [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6), [#11](https://github.com/jasonsoohoo/SignalWorks/issues/11) |
| SW-12 | [#13 Establish communication with external storage](https://github.com/jasonsoohoo/SignalWorks/issues/13) | [#5](https://github.com/jasonsoohoo/SignalWorks/issues/5), [#8](https://github.com/jasonsoohoo/SignalWorks/issues/8) |
| SW-13 | [#14 Implement storage erase, write, and read operations](https://github.com/jasonsoohoo/SignalWorks/issues/14) | [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6), [#13](https://github.com/jasonsoohoo/SignalWorks/issues/13) |
| SW-14 | [#15 Implement capture metadata and validity tracking](https://github.com/jasonsoohoo/SignalWorks/issues/15) | [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6), [#14](https://github.com/jasonsoohoo/SignalWorks/issues/14) |
| SW-15 | [#16 Measure storage timing and firmware memory usage](https://github.com/jasonsoohoo/SignalWorks/issues/16) | [#12](https://github.com/jasonsoohoo/SignalWorks/issues/12), [#14](https://github.com/jasonsoohoo/SignalWorks/issues/14) |
| SW-16 | [#17 Implement the recording FSM using simulated services](https://github.com/jasonsoohoo/SignalWorks/issues/17) | [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6) |
| SW-17 | [#18 Implement button events and debouncing](https://github.com/jasonsoohoo/SignalWorks/issues/18) | [#5](https://github.com/jasonsoohoo/SignalWorks/issues/5), [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6), [#8](https://github.com/jasonsoohoo/SignalWorks/issues/8) |
| SW-18 | [#19 Implement status LEDs and error indications](https://github.com/jasonsoohoo/SignalWorks/issues/19) | [#17](https://github.com/jasonsoohoo/SignalWorks/issues/17), [#18](https://github.com/jasonsoohoo/SignalWorks/issues/18) |
| SW-19 | [#20 Build the computer-side capture parser](https://github.com/jasonsoohoo/SignalWorks/issues/20) | [#6](https://github.com/jasonsoohoo/SignalWorks/issues/6) |
| SW-20 | [#21 Build waveform plotting and measurement tools](https://github.com/jasonsoohoo/SignalWorks/issues/21) | [#20](https://github.com/jasonsoohoo/SignalWorks/issues/20) |
| SW-21 | [#22 Integrate acquisition with buffered storage writes](https://github.com/jasonsoohoo/SignalWorks/issues/22) | [#12](https://github.com/jasonsoohoo/SignalWorks/issues/12), [#15](https://github.com/jasonsoohoo/SignalWorks/issues/15), [#16](https://github.com/jasonsoohoo/SignalWorks/issues/16) |
| SW-22 | [#23 Implement recording finalization and readback verification](https://github.com/jasonsoohoo/SignalWorks/issues/23) | [#22](https://github.com/jasonsoohoo/SignalWorks/issues/22) |
| SW-23 | [#24 Connect the FSM to actual acquisition and storage services](https://github.com/jasonsoohoo/SignalWorks/issues/24) | [#19](https://github.com/jasonsoohoo/SignalWorks/issues/19), [#23](https://github.com/jasonsoohoo/SignalWorks/issues/23) |
| SW-24 | [#25 Implement device-to-computer export](https://github.com/jasonsoohoo/SignalWorks/issues/25) | [#20](https://github.com/jasonsoohoo/SignalWorks/issues/20), [#23](https://github.com/jasonsoohoo/SignalWorks/issues/23) |
| SW-25 | [#26 Verify the complete capture-to-plot workflow](https://github.com/jasonsoohoo/SignalWorks/issues/26) | [#21](https://github.com/jasonsoohoo/SignalWorks/issues/21), [#24](https://github.com/jasonsoohoo/SignalWorks/issues/24), [#25](https://github.com/jasonsoohoo/SignalWorks/issues/25) |
| SW-26 | [#27 Test normal operation and repeated captures](https://github.com/jasonsoohoo/SignalWorks/issues/27) | [#26](https://github.com/jasonsoohoo/SignalWorks/issues/26) |
| SW-27 | [#28 Test failures and recovery](https://github.com/jasonsoohoo/SignalWorks/issues/28) | [#26](https://github.com/jasonsoohoo/SignalWorks/issues/26) |
| SW-28 | [#29 Complete documentation and rehearse the demonstration](https://github.com/jasonsoohoo/SignalWorks/issues/29) | [#27](https://github.com/jasonsoohoo/SignalWorks/issues/27), [#28](https://github.com/jasonsoohoo/SignalWorks/issues/28) |

Existing issue [#1 — function generator](https://github.com/jasonsoohoo/SignalWorks/issues/1) is preserved and referenced by the hardware tasks.

## Dependency overview

The table above is the authoritative task-level dependency list. This diagram summarizes the main development paths.

```mermaid
flowchart TD
    A["Setup and interface agreements"]
    B["Hardware checks"]
    C["ADC and DMA acquisition"]
    D["Flash storage"]
    E["FSM and controls"]
    F["Computer tools"]
    G["Buffered capture and finalization"]
    H["Real FSM and data export"]
    I["Capture to plot"]
    J["Validation and demonstration"]
    A --> B
    B --> C
    B --> D
    A --> E
    A --> F
    C --> G
    D --> G
    G --> H
    E --> H
    F --> H
    H --> I
    I --> J
```

## Definition of done

- The issue's completion criteria pass.
- Relevant code, configuration, and documentation are committed.
- The issue or pull request includes concise evidence: a log, plot, screenshot, measurement, or test result.
- Another team member reviews the work.
- Build and operation instructions are updated when behavior or setup changes.

## Planned repository organization

Create these directories when their implementation begins:

- `firmware/`: board project, configuration, and embedded modules.
- `tools/`: computer-side parsing, export reception, and plotting.
- `docs/`: interfaces, connections, diagrams, and operating instructions.
- `tests/`: small example captures and reproducible test procedures.

Do not commit generated build output or machine-specific settings. Exact tool versions and build/program commands will be added after environment setup is verified.
