# Resource Farming Spec Delta

## ADDED Requirements

### Requirement: Estimate when confirmed regular gathering troops return

The worker SHALL record the time the March action was issued for each confirmed regular resource-node dispatch. With **Estimate Farming Time** enabled for that dispatch, it SHALL read the one-way travel duration beneath **HÀNH QUÂN** on the final **Quân Mới** screen. It SHALL calculate the expected return as the dispatch time plus twice the travel duration plus the existing farming-duration estimate.

#### Scenario: Both durations are available

- **WHEN** a regular march issued at 09:00:00 is confirmed, **Quân Mới** shows `00:00:05` beneath **HÀNH QUÂN**, and the existing estimator calculates `02:11:25`
- **THEN** the expected return is 11:11:35, even if confirmation or estimation completes later

#### Scenario: A return estimate is unavailable

- **WHEN** a regular march is confirmed and either the one-way timer or farming-duration estimate is unavailable
- **THEN** the worker retains the confirmed dispatch with an unavailable return estimate and continues farming the remaining troops and accounts
- **AND** a readable farming-duration estimate is still logged if only the travel timer failed

#### Scenario: An action does not qualify for regular return estimation

- **WHEN** a march goes to an alliance node or the worker cannot confirm a regular dispatch
- **THEN** the action contributes neither a regular dispatch nor an expected return timestamp

#### Scenario: Estimation is turned off for a dispatch

- **WHEN** a regular dispatch is confirmed after starting with **Estimate Farming Time** off
- **THEN** the worker records its dispatch time without reading a march timer or producing an expected return timestamp
