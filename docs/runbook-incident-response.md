# Runbook: Incident Response

## Incident Classification

| Severity | Impact | Example | Response |
|----------|--------|---------|----------|
| P1 | Complete outage or data loss risk | Region down, all transactions failing | Automated failover + immediate page |
| P2 | Significant degradation | >5% error rate, >2s latency | On-call investigates within 15 min |
| P3 | Minor degradation | Elevated latency, single pod issues | Next business day |

---

## P1 Incident: Region Failure

### Detection
- Route53 health check failure → CloudWatch alarm → automatic paging
- Grafana alert: `RegionUnhealthy` fires

### Response Steps
1. **Join incident channel** — #incident-fintech-dr in Slack
2. **Verify automated failover** occurred:
   ```bash
   # Check which region is serving traffic
   curl -s https://api.fintech-dr.example.com/api/v1/region | jq .
   dig api.fintech-dr.example.com
   ```
3. **If automated failover did NOT trigger**, execute manual failover (see runbook-failover.md)
4. **Monitor key metrics**:
   - Transaction success rate (should be > 99.9%)
   - Latency P99 (should be < 1s)
   - Error rate (should be < 0.1%)
5. **Communicate status** to stakeholders every 15 minutes

### Post-Incident
- Create post-mortem document within 24 hours
- Review automated failover logs
- Update runbook if gaps found
- Conduct blameless post-mortem meeting within 48 hours

---

## P2 Incident: High Error Rate

### Detection
- Grafana alert: `HighErrorRate` or `TransactionFailureRateHigh`

### Response Steps
1. **Check application logs**:
   ```bash
   kubectl logs -n fintech-dr -l app=fintech-api --tail=200
   ```
2. **Check pod health**:
   ```bash
   kubectl get pods -n fintech-dr -o wide
   kubectl describe pod <problem-pod> -n fintech-dr
   ```
3. **Check database connectivity**:
   ```bash
   kubectl exec -n fintech-dr -it <pod> -- python -c "
   from models import get_engine
   engine = get_engine()
   with engine.connect() as conn:
       print(conn.execute('SELECT 1').fetchone())
   "
   ```
4. **Check recent deployments**:
   ```bash
   kubectl rollout history deployment/fintech-api -n fintech-dr
   ```
5. **If caused by bad deployment**, rollback:
   ```bash
   kubectl rollout undo deployment/fintech-api -n fintech-dr
   ```

---

## Escalation Path
1. On-call SRE (PagerDuty)
2. Platform Engineering Lead
3. VP Engineering
4. AWS Enterprise Support (for AWS service issues)
