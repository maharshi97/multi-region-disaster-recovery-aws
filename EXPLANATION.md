# Multi-Region Disaster Recovery Infrastructure — Detailed Explanation

## 1. Project Overview (Plain English)

Imagine you run a fintech company that processes thousands of financial transactions every second — payments, transfers, withdrawals. If your system goes down for even 5 minutes, you lose money, customers, and potentially violate financial regulations.

This project builds infrastructure that **automatically recovers from an entire AWS region failure in under 5 minutes**, with less than 1 second of data loss. It runs identical infrastructure in 3 geographic regions: US East (Virginia), US West (Oregon), and Europe (Ireland). If Virginia goes down, Oregon takes over automatically — no human intervention required.

The key components are:
- A **transaction processing API** (Python/FastAPI) that records financial transactions
- **Aurora Global Database** that replicates data across all 3 regions in under 1 second
- **Route53 DNS failover** that detects region failures and reroutes traffic
- A **Lambda function** that automates the entire failover process
- **Automated DR drills** that test the failover every week

## 2. Architecture Deep-Dive

### Component 1: Transaction API (`app/main.py`)

The API is built with FastAPI, a modern Python framework. It handles:

- **POST /api/v1/transactions** — Creates a financial transaction. This is the write path.
- **GET /api/v1/transactions** — Lists transactions. Reads from a read replica for performance.
- **GET /health** — Comprehensive health check that Route53 monitors to detect failures.

Key design choices in the API:
- **Idempotency**: Every transaction requires an `idempotency_key`. If the client retries (e.g., during a failover), the same key returns the existing transaction instead of creating a duplicate. This is critical for financial systems — you can't charge someone twice.
- **Read/Write splitting**: Writes go to the Aurora primary, reads go to the read replica. This reduces load on the primary and takes advantage of Aurora's reader endpoints.
- **Region awareness**: Every transaction records which region processed it (`region` field). This creates an audit trail showing where transactions were processed, especially important during failover events.

### Component 2: Aurora Global Database (`terraform/modules/aurora/`)

Aurora Global Database is the backbone of our data strategy:

- **Primary cluster** (us-east-1): Accepts writes. Has 2 instances (writer + reader) for high availability within the region.
- **Secondary clusters** (us-west-2, eu-west-1): Read-only replicas. Each has 1 instance. They receive replicated data with < 1 second lag.

When failover is needed, the secondary cluster is **detached from the global cluster**, which promotes it to a standalone writer. This is the fastest way to get a writable database in another region.

The replication uses storage-level replication (not logical replication), which is why the lag is so low — it's replicating at the storage layer, not replaying SQL statements.

### Component 3: Route53 DNS Failover (`terraform/modules/dns-failover/`)

Route53 is configured with:
- **Health checks** (10-second interval) that hit `/health` on each region's ALB
- **Failover routing**: `api.fintech-dr.example.com` resolves to the primary ALB. If the primary health check fails, Route53 automatically returns the secondary ALB IP.
- **Latency-based routing**: `api-regional.fintech-dr.example.com` routes users to the closest healthy region.

### Component 4: Failover Lambda (`app/failover_lambda.py`)

When CloudWatch detects that a Route53 health check has failed:
1. Alarm fires → SNS topic → Lambda function
2. Lambda checks if the failure is real (not a transient blip)
3. Lambda updates Route53 to point to the healthy region
4. If the primary region failed, Lambda promotes the Aurora secondary cluster
5. Lambda sends a notification via SNS so the ops team knows

### Component 5: CloudFront + WAF (`terraform/modules/cloudfront/`)

CloudFront sits in front of everything:
- **Global edge**: Users connect to the nearest CloudFront edge location, reducing latency
- **WAF**: Rate limiting (2000 req/IP), AWS managed rules for common attacks and bad inputs
- **DDoS protection**: AWS Shield Standard is included with CloudFront

## 3. Technology Choices

### Why Aurora Global Database over DynamoDB Global Tables?
DynamoDB Global Tables uses eventual consistency and conflict resolution for multi-region writes. For financial transactions, we need ACID compliance — you can't have two regions independently processing the same transaction and resolving conflicts later. Aurora's single-writer model ensures consistency.

### Why Active-Passive over Active-Active?
Active-active with financial transactions means both regions accept writes simultaneously. This creates the "dual-write problem" — what happens if the same $100 is transferred twice, once in each region? The conflict resolution complexity isn't worth it when active-passive with fast failover meets our SLA.

### Why 3 Regions instead of 2?
Two regions means if one fails, you're running on a single region with zero redundancy. With three regions, even during a failover you still have a backup. It also provides geographic diversity (US East, US West, Europe).

### Why Lambda for Failover instead of Step Functions?
Step Functions add orchestration overhead. Our failover is a simple linear process: validate → update DNS → promote DB → notify. Lambda's 300-second timeout is more than sufficient. If we needed complex branching or human approval, Step Functions would make sense.

### Why Kustomize over Helm for Multi-Region?
Kustomize's overlay model maps naturally to our multi-region setup: same base manifests, different patches per region (different image registries, resource limits, region labels). Helm would work too, but Kustomize's simplicity wins for this use case.

## 4. Code Walkthrough

### `app/main.py` — Transaction API

The application starts with metric definitions (lines 29-54). These Prometheus metrics are the foundation of our observability:
- `http_requests_total` — counts every request, labeled by method, endpoint, status, and **region**
- `transactions_total` — counts transactions by type, status, and region
- `region_health_status` — binary gauge (1=healthy, 0=unhealthy) that drives failover alerts

The `lifespan` context manager (line 57) initializes database connections on startup. Note the fallback logic — if the read replica is unavailable, it falls back to the primary for reads. This graceful degradation means the app still works even if the read replica has issues.

The `create_transaction` endpoint (line 175) implements the idempotency pattern:
1. Check Redis cache for the idempotency key → fast path
2. Check database for the idempotency key → fallback if Redis is down
3. Create transaction, set status to PROCESSING, then COMPLETED
4. Cache the idempotency key in Redis with 1-hour TTL

### `terraform/main.tf` — Root Module

This file orchestrates the entire infrastructure using multi-provider configuration. Three `provider "aws"` blocks with different aliases (`primary`, `secondary`, `tertiary`) allow a single Terraform run to manage resources in all 3 regions.

The module calls follow a pattern: VPC → EKS → Aurora → DNS → CloudFront → Lambda. Each module receives its provider via the `providers` block, ensuring resources are created in the correct region.

### `terraform/modules/aurora/main.tf` — Global Database

The Aurora module uses `configuration_aliases` to manage resources across 3 providers. The key resource relationships:
- `aws_rds_global_cluster` creates the global cluster (region-agnostic)
- `aws_rds_cluster.primary` joins the global cluster and accepts writes
- `aws_rds_cluster.secondary` and `tertiary` join as read replicas

The `depends_on` on secondary/tertiary ensures they're created after the primary — Aurora requires the primary to exist before adding secondaries.

### `kubernetes/base/deployment.yaml` — Pod Specification

Key features:
- **topologySpreadConstraints** ensures pods are spread across AZs — if one AZ goes down, pods in other AZs keep serving
- **readinessProbe**, **livenessProbe**, **startupProbe** — three-layer health checking
- **securityContext** runs as non-root, read-only filesystem, drops all capabilities — defense in depth

### `monitoring/prometheus/alerts.yml` — SLO-Based Alerting

Alerts are structured around SLOs, not infrastructure metrics:
- "Error rate exceeds 0.1%" maps directly to our 99.9% success rate SLO
- "Aurora replication lag > 60s" maps to our RPO < 1 minute requirement
- "Multiple failovers in 1 hour" detects flapping that could indicate a deeper issue

## 5. Key Concepts Explained

### Recovery Time Objective (RTO)
How long it takes to restore service after a failure. Our RTO target is < 5 minutes. This is measured from the moment the failure occurs to when users can successfully complete transactions again.

### Recovery Point Objective (RPO)
The maximum acceptable amount of data loss measured in time. Our RPO target is < 1 minute. With Aurora Global Database sub-second replication, our actual RPO is typically < 1 second.

### Active-Passive vs Active-Active
- **Active-Passive**: One region handles all traffic; others are on standby. Simpler to operate, no conflict resolution needed.
- **Active-Active**: All regions handle traffic simultaneously. Higher availability but complex data consistency challenges.

### Aurora Global Database Replication
Unlike traditional database replication (which replays SQL statements), Aurora uses **storage-level replication**. The shared storage volume replicates data blocks across regions, achieving sub-second lag. This is why Aurora Global Database can offer < 1 second RPO.

### DNS Failover with Route53
Route53 health checks monitor endpoints and automatically update DNS responses when a failure is detected. The TTL (Time To Live) on DNS records determines how quickly clients pick up the change. With a 60-second TTL, most clients will route to the new region within 60 seconds.

### Idempotency in Financial Systems
In distributed systems, clients may retry requests (especially during failovers). Without idempotency, a retried payment could charge a customer twice. By requiring a unique `idempotency_key` per transaction, the system detects retries and returns the original result instead of processing again.

### Topology Spread Constraints
Kubernetes can spread pods across failure domains (AZs). `maxSkew: 1` with `whenUnsatisfiable: DoNotSchedule` ensures pods are evenly distributed — if you have 3 pods and 3 AZs, each AZ gets exactly 1 pod.

## 6. Common Interview Questions

### Q1: How does your failover process work end-to-end?
Route53 health checks monitor each region every 10 seconds. After 3 consecutive failures (30s), the health check status changes. CloudWatch alarm evaluates for 2 periods (2 minutes). SNS triggers a Lambda function that validates the failure, updates Route53 DNS to point to the secondary region, and promotes the Aurora read replica to a standalone writer. Total RTO: < 5 minutes.

### Q2: What happens to in-flight transactions during failover?
In-flight transactions on the failed region will fail. Clients should retry with the same idempotency key. The new primary region will process the retry as a new transaction. Since Aurora replication lag is < 1 second, transactions that were committed before the failure are already available in the secondary region.

### Q3: How do you ensure data consistency across regions?
We use active-passive architecture with a single writer (Aurora primary). All writes go through one region, eliminating write conflicts. Aurora Global Database handles replication at the storage level with < 1 second lag.

### Q4: What's your RPO and how do you achieve it?
RPO < 1 minute. Aurora Global Database replicates at the storage level with typical lag of < 100ms. Even in the worst case, data loss is under 1 second.

### Q5: How do you test your DR setup?
Automated weekly DR drills via GitHub Actions. The drill inverts Route53 health checks to simulate a region failure, monitors for failover, validates post-failover health, then restores. Results are reported and stored.

### Q6: What happens if two regions fail simultaneously?
The tertiary region (eu-west-1) takes over. If all three fail, our monitoring alerts with a P0/SEV1 "all regions down" incident that requires manual intervention.

### Q7: Why not use AWS Global Accelerator?
Route53 failover meets our RTO requirements at 60% lower cost. Global Accelerator's anycast IPs provide faster failover but the monthly cost ($18/accelerator + data transfer) isn't justified when Route53 failover achieves < 5 min RTO.

### Q8: How do you handle the Aurora promotion being irreversible?
The failback procedure creates a new global cluster from the promoted secondary, then adds the original primary as a new secondary. This is documented in the runbook and practiced during DR drills.

### Q9: What security measures are in place?
WAF with rate limiting and AWS managed rules, Network Policies restricting pod communication, encrypted data in transit and at rest (Aurora TDE + KMS), IRSA for pod IAM roles, non-root containers with read-only filesystems, Trivy scanning in CI/CD.

### Q10: How do you monitor replication lag?
Aurora provides CloudWatch metrics for replication lag. We have a Prometheus alert that fires if lag exceeds 60 seconds (RPO at risk). The Grafana dashboard shows real-time lag across all regions.

### Q11: What's the cost difference between active-passive and active-active?
Active-active requires full compute capacity in all regions. Active-passive runs secondary/tertiary at ~60% capacity (smaller node groups, fewer instances). For our setup, this saves approximately $1,500/month.

### Q12: How does CloudFront help during failover?
CloudFront caches responses at edge locations worldwide. During failover, health check responses are cached for 5-10 seconds, reducing load on the recovering system. The WAF also prevents abuse during the vulnerable failover window.

## 7. Troubleshooting Guide

### Problem: Health check shows unhealthy but application is running
**Cause**: ALB may not be routing to the correct target group, or the `/health` endpoint is returning 503 due to a database connection issue.
**Fix**: Check target group health in AWS Console. Verify database connectivity from the pod:
```bash
kubectl exec -n fintech-dr -it <pod> -- curl localhost:8000/health
```

### Problem: Failover Lambda didn't trigger
**Cause**: SNS subscription may not be confirmed, Lambda dead letter queue may be full, or CloudWatch alarm may not have fired.
**Fix**: Check CloudWatch alarm state, SNS subscription status, and Lambda CloudWatch logs.

### Problem: Aurora promotion failed
**Cause**: Cluster may already be detached from global cluster, or there may be a pending modification.
**Fix**: Check cluster status: `aws rds describe-db-clusters`. If already standalone, proceed with DNS update only.

### Problem: DNS not resolving to new region after failover
**Cause**: DNS TTL caching. Default TTL is 60 seconds.
**Fix**: Wait for TTL to expire. Check propagation: `dig api.fintech-dr.example.com`. For immediate resolution, use `nslookup` against Route53's authoritative nameservers.

### Problem: High replication lag (> 60s)
**Cause**: Large write volume or cross-region network issues.
**Fix**: Check Aurora CloudWatch metrics for write throughput. Consider scaling up the primary instance class. If network, check VPC peering and Transit Gateway status.

## 8. Further Reading

- [Aurora Global Database Documentation](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database.html)
- [Route53 Health Checks and DNS Failover](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/dns-failover.html)
- [Building Multi-Region Architectures on AWS](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-workloads-on-aws.html)
- [AWS Well-Architected — Reliability Pillar](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html)
- [Kubernetes Topology Spread Constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Building Resilient Services at Prime Video with Chaos Engineering](https://aws.amazon.com/blogs/opensource/building-resilient-services-at-prime-video-with-chaos-engineering/)
- [Google SRE Book — Managing Incidents](https://sre.google/sre-book/managing-incidents/)
- [AWS re:Invent — Multi-Region Application Architecture](https://www.youtube.com/results?search_query=aws+reinvent+multi+region+architecture)
