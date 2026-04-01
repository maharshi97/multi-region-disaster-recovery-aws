# Runbook: Disaster Recovery Failover

## Overview
This runbook covers automated and manual DR failover procedures for the Fintech multi-region platform.

## Severity Levels
| Level | Description | Response Time |
|-------|-------------|---------------|
| SEV1  | Complete region outage | Automated (< 5 min) |
| SEV2  | Partial degradation | Manual assessment needed |
| SEV3  | Performance degradation | Monitor, potential manual failover |

---

## Automated Failover (SEV1)

### What Happens Automatically
1. Route53 health check detects unhealthy region (30s detection)
2. CloudWatch alarm triggers (60s evaluation)
3. SNS delivers alarm to failover Lambda
4. Lambda validates failure across multiple signals
5. Lambda updates Route53 DNS → healthy region
6. Lambda promotes Aurora secondary (if primary region failed)
7. Lambda sends notification to ops team via SNS

### Post-Automated-Failover Checklist
- [ ] Verify DNS is resolving to the correct region: `dig api.fintech-dr.example.com`
- [ ] Check application health: `curl https://api.fintech-dr.example.com/health`
- [ ] Verify transaction processing: check Grafana dashboard for TPS
- [ ] Check Aurora cluster status: `aws rds describe-db-clusters`
- [ ] Monitor error rates for 15 minutes
- [ ] Update incident channel with status

---

## Manual Failover (SEV2/SEV3)

### Prerequisites
- AWS CLI configured with appropriate credentials
- kubectl configured for all 3 EKS clusters

### Step 1: Assess the Situation
```bash
# Check Route53 health checks
aws route53 get-health-check-status --health-check-id <HC_ID>

# Check all regions' health
for REGION in us-east-1 us-west-2 eu-west-1; do
  echo "=== $REGION ==="
  aws eks update-kubeconfig --name fintech-dr-$REGION --region $REGION
  kubectl get pods -n fintech-dr
done
```

### Step 2: Update DNS
```bash
# Point api.fintech-dr.example.com to the secondary region
aws route53 change-resource-record-sets \
  --hosted-zone-id ZXXXXXXXXXX \
  --change-batch '{
    "Changes": [{
      "Action": "UPSERT",
      "ResourceRecordSet": {
        "Name": "api.fintech-dr.example.com",
        "Type": "A",
        "SetIdentifier": "failover-primary",
        "Failover": "PRIMARY",
        "AliasTarget": {
          "HostedZoneId": "<SECONDARY_ALB_ZONE_ID>",
          "DNSName": "<SECONDARY_ALB_DNS>",
          "EvaluateTargetHealth": true
        }
      }
    }]
  }'
```

### Step 3: Promote Aurora Replica (if primary region DB is down)
```bash
# Detach secondary cluster from global cluster (promotes to standalone writer)
aws rds remove-from-global-cluster \
  --global-cluster-identifier fintech-dr-global-db \
  --db-cluster-identifier arn:aws:rds:us-west-2:ACCOUNT:cluster:fintech-dr-secondary
```

### Step 4: Verify
```bash
# Check new primary endpoint
curl -s https://api.fintech-dr.example.com/health | jq .

# Check transaction processing
curl -s https://api.fintech-dr.example.com/api/v1/region | jq .

# Monitor for 15 minutes
watch -n 5 'curl -s https://api.fintech-dr.example.com/health | jq .status'
```

---

## Failback Procedure

### After the original primary region is recovered:

1. **Do NOT immediately fail back** — wait at least 30 minutes to confirm stability
2. Re-create Aurora Global Database with the current primary:
   ```bash
   aws rds create-global-cluster \
     --global-cluster-identifier fintech-dr-global-db-v2 \
     --source-db-cluster-identifier arn:aws:rds:us-west-2:ACCOUNT:cluster:fintech-dr-secondary
   ```
3. Add original primary as a secondary:
   ```bash
   aws rds create-db-cluster \
     --db-cluster-identifier fintech-dr-primary-v2 \
     --global-cluster-identifier fintech-dr-global-db-v2 \
     --engine aurora-postgresql \
     --region us-east-1
   ```
4. Wait for data sync to complete (monitor replication lag)
5. Plan a maintenance window for controlled failback
6. Execute failback during low-traffic period

---

## Contacts
| Role | Contact |
|------|---------|
| SRE On-Call | PagerDuty rotation |
| Platform Lead | Maharshi Pathak |
| AWS TAM | Support escalation |
