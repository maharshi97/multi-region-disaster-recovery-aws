# ADR-002: Automated Failover via Lambda + SNS + Route53

## Status
Accepted

## Context
Manual failover requires on-call engineers to:
1. Detect the issue (via alerts)
2. Decide whether to fail over (human judgment)
3. Execute runbook steps (DNS changes, DB promotion)

In past incidents at similar companies, this process takes 15-45 minutes — far exceeding our 5-minute RTO target.

## Decision
Implement **fully automated failover** using:

1. **Route53 Health Checks** (10-second interval) monitor each region's `/health` endpoint
2. **CloudWatch Alarms** trigger when health checks fail for 2+ evaluation periods
3. **SNS** delivers alarm to a **Lambda function**
4. **Lambda** orchestrates the failover:
   - Updates Route53 DNS records to point to the healthy region
   - Promotes Aurora secondary cluster (detaches from global cluster)
   - Sends notification via SNS to ops team
   - Records metrics for RTO tracking

### Safeguards:
- Lambda checks multiple health sources before proceeding (not just the alarm trigger)
- Dead letter queue captures failed invocations
- Failover flapping detection: if >2 failovers in 1 hour, alert but don't auto-failover
- All failover events logged to CloudWatch and pushed to Slack

## Consequences

### Positive
- RTO consistently < 5 minutes (Route53 TTL + health check interval + Lambda execution)
- No human in the loop for initial failover (reduces MTTR)
- Repeatable: same process every time, no runbook drift
- Testable: weekly automated DR drills validate the pipeline

### Negative
- Risk of false positive triggering unnecessary failover (mitigated by multi-check validation)
- Aurora promotion is irreversible — requires manual re-establishment of global cluster
- Lambda cold start could add 1-2 seconds to failover time
- Automated failover doesn't address application-level issues (e.g., bad deploy causing 500s)
