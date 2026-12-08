# RolloutLab

A browser-based canary release simulator. “No errors yet” is not enough evidence to ship: the new release might be slow, or it might simply have seen too little traffic.

## What it shows

- **A release timeline.** Split synthetic traffic between a stable version and a candidate, from 5% through 90%. Promote to 100% only after every measured stage passes.
- **Cohort evidence.** Compare p95 latency and error rate for both versions against the guardrail. Select any sampled stage to see the exact checks the release policy evaluated and how it reached its decision.
- **Policy replay.** Pin a result, change a threshold, and compare the two outcomes. Measurements at shared stages are identical when the scenario is unchanged; the only variable is the release policy.

## Two-minute interview story

The latency scenario shows a candidate that looks healthy on error rate but rolls back when its p95 rises at 50%. The sparse-traffic scenario makes a different decision: the candidate is **paused** at 5%, not rolled back, because the small cohort has not met the sample floor. Pin a healthy run and raise the floor from 100 to 151 to show how a policy change alone alters the decision.

## Design

The browser sends a scenario and policy to a Python API and plots its response. Each stage uses seeded, separate cohorts with synthetic HTTP outcomes and latency observations. The backend checks the minimum request count in **both** cohorts before comparing the candidate's absolute error percentage and p95 relative to stable. Threshold comparisons use unrounded values and equality passes; the UI rounds for display. Low samples pause the rollout, a breach of either guardrail rolls back, and passing four sampled stages promotes the candidate. No stable comparison is invented at 100%.

In a real deployment, the simulator's weights would map to a traffic controller and its measurements to release-segmented telemetry from a system such as CloudWatch or Prometheus. This is a local simulation, not a deployed cloud service. It doesn't implement confidence intervals, sustained-breach windows, ongoing sampling after a pause, or a production rollback.

[Local setup and testing guide](docs/RUN.md)
