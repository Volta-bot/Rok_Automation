# Session Reporting Spec Delta

## ADDED Requirements

### Requirement: Recommend when to start the next farming run

If **Estimate Farming Time** was enabled at launch or for a confirmed regular dispatch, the report SHALL sort the valid return timestamps and use all confirmed regular dispatches as the denominator. It SHALL give the earliest local date and time when the expected return share exceeds the threshold and show the remaining wait in parentheses. If too few estimates succeed, it SHALL give the valid estimate and dispatch counts and state that a restart time could not be calculated.

#### Scenario: The percentage is reached exactly before it is exceeded

- **WHEN** five regular marches were confirmed, four have valid estimates, and the threshold is 60%
- **THEN** the fourth earliest expected return is the recommendation, because three returning troops are exactly 60%

#### Scenario: One of the inputs was unreadable

- **WHEN** five regular marches were confirmed, three have valid estimates, and the threshold is 60%
- **THEN** the report states that three of five estimates succeeded and a restart time could not be calculated

#### Scenario: Several troops return at the same time

- **WHEN** enough valid return timestamps share the same time to take the share of returned troops above the threshold
- **THEN** that shared time is the recommendation

#### Scenario: The report includes the wait until the recommended time

- **WHEN** the report is produced 75 minutes before the recommended local time
- **THEN** it displays the recommended time followed by `(wait 01:15:00)`

#### Scenario: The recommended time has already passed

- **WHEN** the report is produced after the recommended time
- **THEN** it displays the recommended time followed by `(wait 00:00:00)`

#### Scenario: The worker resumes an older checkpoint

- **WHEN** a run starts with saved dispatches from an earlier execution
- **THEN** only dispatches confirmed in the current execution contribute to its count and return times

#### Scenario: A regular farming run dispatches no troops

- **WHEN** a regular farming run starts with estimation enabled and confirms no regular dispatches
- **THEN** the report states that zero of zero estimates succeeded and a restart time could not be calculated

#### Scenario: Estimation stays off

- **WHEN** **Estimate Farming Time** stays off for the whole run
- **THEN** the report omits the restart recommendation
