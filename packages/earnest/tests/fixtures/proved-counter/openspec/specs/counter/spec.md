# counter Specification

## Purpose

Tell the clerk how many slots of a counter are free.

## Requirements

### Requirement: Free slots

`shop-req-12`

The counter SHALL report its capacity less the occupied slots, and zero when it is full or over capacity.

#### Scenario: Room remains

`shop-scn-3`

- **GIVEN** a counter with room for 5
- **WHEN** 2 slots are occupied
- **THEN** 3 slots are free

#### Scenario: Exactly full

`shop-scn-4`

- **GIVEN** a counter with room for 5
- **WHEN** 5 slots are occupied
- **THEN** 0 slots are free
