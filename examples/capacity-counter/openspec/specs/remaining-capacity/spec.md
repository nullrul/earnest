# remaining-capacity Specification

## Purpose

Report how many slots remain available for a given capacity and occupancy.

## Requirements

### Requirement: Return the number of unoccupied slots

`capacity-req-1`

Given capacity and occupied slots as nonnegative whole numbers, the counter SHALL return their difference when occupancy is below capacity. If occupancy is at or above capacity, it SHALL return zero.

#### Scenario: Room remains

`capacity-scn-1`

- **GIVEN** a capacity of 5 and 2 occupied slots
- **WHEN** remaining capacity is calculated
- **THEN** the result is 3

#### Scenario: Exactly full

`capacity-scn-2`

- **GIVEN** a capacity of 5 and 5 occupied slots
- **WHEN** remaining capacity is calculated
- **THEN** the result is 0

#### Scenario: Over capacity

`capacity-scn-3`

- **GIVEN** a capacity of 5 and 6 occupied slots
- **WHEN** remaining capacity is calculated
- **THEN** the result is 0

#### Scenario: No capacity

`capacity-scn-4`

- **GIVEN** a capacity of 0 and 0 occupied slots
- **WHEN** remaining capacity is calculated
- **THEN** the result is 0
