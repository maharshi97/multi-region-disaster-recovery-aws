# ADR-001: Multi-Region Active-Passive Architecture with Aurora Global Database

## Status
Accepted

## Context
Our fintech platform processes 10,000 transactions per second and requires 99.99% uptime (< 52.6 minutes downtime per year). A single-region deployment cannot meet this SLA because:

- AWS regions historically experience outages lasting 30 minutes to several hours
- Financial regulations require data resiliency across geographically separated locations
- Customer SLAs mandate RTO < 5 minutes and RPO < 1 minute

## Decision
We will implement an **active-passive multi-region** architecture across 3 AWS regions:

- **Primary (us-east-1)**: Active — handles all write traffic
- **Secondary (us-west-2)**: Warm standby — receives replicated data, ready to promote
- **Tertiary (eu-west-1)**: Warm standby — additional redundancy for catastrophic scenarios

### Key Technology Choices:

1. **Aurora Global Database** over DynamoDB Global Tables: We chose Aurora PostgreSQL because our transaction processing requires ACID compliance, complex joins, and strong consistency. DynamoDB's eventual consistency model doesn't meet financial regulations.

2. **Route53 Failover** over Global Accelerator: Route53 health-check-based failover provides sufficient RTO for our needs and costs significantly less than Global Accelerator at our traffic volume.

3. **Active-Passive** over Active-Active: Active-active with financial transactions introduces complex conflict resolution. The operational complexity of dual-write architectures with money is not justified — active-passive with fast failover meets our SLA.

## Consequences

### Positive
- RTO < 5 minutes via automated failover Lambda + Route53 health checks
- RPO < 1 second via Aurora Global Database replication (typically < 100ms lag)
- Clear operational model: one primary writer, automated promotion on failure
- Lower cost than active-active (secondary/tertiary regions run smaller instances)

### Negative
- Write capacity is limited to a single region (horizontal write scaling requires sharding)
- During failover, there's a brief period where the secondary is read-only before promotion completes
- Cross-region data transfer costs (~$0.02/GB between regions)
- Increased Terraform and operational complexity managing 3 regions
