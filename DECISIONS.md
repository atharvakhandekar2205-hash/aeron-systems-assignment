# Engineering Decisions

## Objective
Build a reproducible, explainable quality-screening pipeline for environmental station data.

## Processing
The system processes each station independently and preserves the original observations.

## Timestamp quality
Invalid timestamps, duplicates and missing observation intervals are screened.

## Physical plausibility
Broad temperature and relative-humidity limits are used as preliminary checks. They are not a substitute for sensor-specific specifications.

## Flatline detection
Repeated measurements are treated as candidates for review, not automatic sensor failures. Zero rainfall and zero solar radiation are legitimate environmental conditions and are suppressed as generic flatline alerts in this final review stage.

## Abrupt changes
Abrupt changes are retained as review candidates because real weather events can produce rapid changes.

## Exclusion policy
No source observations are deleted. Previous exclusion recommendations are changed to review pending verification.

## Priority score
The station inspection score is a transparent weighted heuristic combining physical violations, duplicate events, gaps, abrupt changes and capped flatline contributions. It is not a probability or calibrated reliability metric.

## Limitations
- Broad screening limits require validation against sensor specifications.
- No verified fault labels are available for supervised learning.
- Flatline detection needs temporal and operational context.
- Cross-sensor and neighboring-station consistency checks remain future improvements.
- Heuristic rankings require human review.

## Future work
- Integrate sensor metadata and maintenance logs.
- Add solar-elevation-aware radiation checks.
- Add temporal and cross-sensor consistency analysis.
- Validate thresholds against confirmed faults.
- Add unit and integration tests.
- Benchmark processing on larger datasets.
