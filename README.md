# Multi-Region Disaster Recovery Infrastructure for Fintech Platform

## Business Problem

A fintech startup processing **10,000 transactions per second** needs **99.99% uptime** across 3 AWS regions. A single region outage lasting even 30 minutes would violate SLAs, cost $500K+ in lost revenue, and damage customer trust. The platform requires:

- **RTO < 5 minutes** — Recovery Time Objective: how fast we recover
- **RPO < 1 minute** — Recovery Point Objective: maximum acceptable data loss
- **Automated failover** — no human in the loop for initial DR response
- **Weekly DR drills** — automated testing to validate failover works

## Architecture

```mermaid
graph TB
    subgraph "Global Edge"
        CF[CloudFront + WAF]
        R53[Route53<br/>Failover DNS]
    end

    subgraph "us-east-1 (Primary)"
        ALB1[Application Load Balancer]
        EKS1[EKS Cluster<br/>3 nodes]
        API1[Fintech API<br/>3 replicas]
        AURORA1[(Aurora PostgreSQL<br/>Writer + Reader)]
        REDIS1[ElastiCache Redis]
        HC1[Route53<br/>Health Check]
    end

    subgraph "us-west-2 (Secondary)"
        ALB2[Application Load Balancer]
        EKS2[EKS Cluster<br/>2 nodes]
        API2[Fintech API<br/>2 replicas]
        AURORA2[(Aurora PostgreSQL<br/>Read Replica)]
        REDIS2[ElastiCache Redis]
        HC2[Route53<br/>Health Check]
    end

    subgraph "eu-west-1 (Tertiary)"
        ALB3[Application Load Balancer]
        EKS3[EKS Cluster<br/>2 nodes]
        API3[Fintech API<br/>2 replicas]
        AURORA3[(Aurora PostgreSQL<br/>Read Replica)]
        REDIS3[ElastiCache Redis]
        HC3[Route53<br/>Health Check]
    end

    subgraph "DR Automation"
        CW[CloudWatch Alarms]
        SNS[SNS Topics]
        LAMBDA[Failover Lambda]
    end

    CF --> R53
    R53 -->|Primary| ALB1
    R53 -->|Failover| ALB2
    R53 -.->|Tertiary| ALB3

    ALB1 --> EKS1 --> API1
    API1 --> AURORA1
    API1 --> REDIS1
    HC1 -->|monitors| ALB1

    ALB2 --> EKS2 --> API2
    API2 --> AURORA2
    API2 --> REDIS2
    HC2 -->|monitors| ALB2

    ALB3 --> EKS3 --> API3
    API3 --> AURORA3
    API3 --> REDIS3
    HC3 -->|monitors| ALB3

    AURORA1 -->|"< 1s replication"| AURORA2
    AURORA1 -->|"< 1s replication"| AURORA3

    HC1 --> CW
    HC2 --> CW
    HC3 --> CW
    CW --> SNS --> LAMBDA
    LAMBDA -->|Update DNS| R53
    LAMBDA -->|Promote Replica| AURORA2
```

## Tech Stack

| Technology | Version | Purpose |
|---|---|---|
| Python / FastAPI | 3.12 / 0.115 | Transaction processing API |
| PostgreSQL (Aurora) | 16.4 | ACID-compliant transaction storage |
| Aurora Global Database | - | Sub-second cross-region replication |
| Redis (ElastiCache) | 7.x | Idempotency cache, session store |
| Terraform | >= 1.7 | Infrastructure as Code across 3 regions |
| AWS EKS | 1.31 | Kubernetes orchestration |
| Route53 | - | DNS failover with health checks |
| CloudFront + WAF | - | Global CDN + DDoS/rate-limit protection |
| Lambda | Python 3.12 | Automated failover orchestrator |
| Prometheus | 2.53 | Metrics collection |
| Grafana | 11.4 | DR observability dashboard |
| GitHub Actions | - | CI/CD with multi-region deployment |
| Kustomize | - | Per-region Kubernetes configuration |
| Docker | - | Application containerization |

## Project Structure

```
├── app/
│   ├── main.py                  # FastAPI application
│   ├── models.py                # SQLAlchemy models
│   ├── config.py                # Multi-region settings
│   ├── health_checker.py        # Cross-region health monitoring
│   ├── failover_lambda.py       # Lambda handler for automated DR
│   └── requirements.txt
├── docker/
│   ├── Dockerfile               # Production multi-stage build
│   ├── Dockerfile.dev           # Development with hot-reload
│   └── docker-compose.yml       # Local development stack
├── terraform/
│   ├── main.tf                  # Root module — 3 regions
│   ├── variables.tf
│   ├── outputs.tf
│   ├── backend.tf
│   ├── modules/
│   │   ├── vpc/                 # VPC with public/private/database subnets
│   │   ├── eks/                 # EKS cluster with managed nodes
│   │   ├── aurora/              # Aurora Global Database (3 regions)
│   │   ├── dns-failover/        # Route53 health checks & failover
│   │   ├── cloudfront/          # CloudFront + WAFv2
│   │   └── failover-lambda/     # Automated DR Lambda
│   └── environments/
│       ├── dev/
│       └── prod/
├── kubernetes/
│   ├── base/                    # Shared K8s manifests
│   │   ├── deployment.yaml
│   │   ├── service.yaml
│   │   ├── ingress.yaml
│   │   ├── hpa.yaml
│   │   ├── pdb.yaml
│   │   ├── networkpolicy.yaml
│   │   └── kustomization.yaml
│   └── overlays/
│       ├── us-east-1/           # Primary region config
│       ├── us-west-2/           # Secondary region config
│       └── eu-west-1/           # Tertiary region config
├── .github/workflows/
│   ├── ci.yml                   # Build, test, scan
│   ├── deploy.yml               # Multi-region rolling deploy
│   └── dr-test.yml              # Weekly automated DR drills
├── monitoring/
│   ├── prometheus/
│   │   ├── prometheus.yml
│   │   └── alerts.yml           # SLO-based alerts
│   └── grafana/
│       ├── dr-dashboard.json    # Multi-region DR dashboard
│       ├── datasources.yml
│       └── dashboards.yml
├── scripts/
│   └── dr-test.py               # DR drill automation script
├── docs/
│   ├── adr-001-multi-region-architecture.md
│   ├── adr-002-automated-failover.md
│   ├── runbook-failover.md
│   └── runbook-incident-response.md
├── README.md
└── EXPLANATION.md
```

## Prerequisites

- **AWS Account** with permissions for EKS, RDS, Route53, Lambda, CloudFront, WAF
- **AWS CLI v2** configured with credentials
- **Terraform >= 1.7**
- **kubectl** and **kustomize**
- **Docker** and **Docker Compose**
- **Python 3.12+**
- **GitHub CLI** (`gh`) for repo creation

## Quick Start

### 1. Run Locally with Docker Compose

```bash
cd docker
docker compose up -d

# API is available at http://localhost:8000
# Prometheus at http://localhost:9090
# Grafana at http://localhost:3000 (admin/admin)
```

### 2. Test API Endpoints

```bash
# Health check
curl http://localhost:8000/health | jq .

# Create a transaction
curl -X POST http://localhost:8000/api/v1/transactions \
  -H "Content-Type: application/json" \
  -d '{
    "transaction_type": "payment",
    "amount": 150.00,
    "source_account": "ACC-001",
    "destination_account": "ACC-002",
    "idempotency_key": "txn-001"
  }' | jq .

# List transactions
curl http://localhost:8000/api/v1/transactions | jq .

# View region info
curl http://localhost:8000/api/v1/region | jq .
```

### 3. Deploy Infrastructure

```bash
cd terraform

# Initialize
terraform init

# Plan for production
terraform plan -var-file=environments/prod/terraform.tfvars.example

# Apply (creates resources in 3 regions)
terraform apply -var-file=environments/prod/terraform.tfvars.example
```

### 4. Deploy Application to All Regions

```bash
# Deploy to each EKS cluster
for REGION in us-east-1 us-west-2 eu-west-1; do
  aws eks update-kubeconfig --name fintech-dr-${REGION} --region ${REGION}
  kustomize build kubernetes/overlays/${REGION} | kubectl apply -f -
done
```

## Architecture Deep Dive

### Multi-Region Data Flow

1. **User request** → CloudFront (edge caching + WAF protection)
2. **DNS resolution** → Route53 resolves to the primary region's ALB (failover routing)
3. **Load balancing** → ALB distributes across EKS pods (topology-aware)
4. **Transaction processing** → FastAPI validates, checks idempotency (Redis), writes to Aurora
5. **Data replication** → Aurora Global Database replicates to us-west-2 and eu-west-1 in < 1 second
6. **Read traffic** → Can be served from any region's read replica

### Failover Sequence (< 5 minutes RTO)

| Time | Event |
|------|-------|
| T+0s | Region failure occurs |
| T+30s | Route53 health check detects failure (3 consecutive failures × 10s interval) |
| T+90s | CloudWatch alarm triggers (2 evaluation periods × 60s) |
| T+91s | SNS delivers alarm to failover Lambda |
| T+95s | Lambda validates failure, updates Route53 DNS |
| T+100s | Lambda promotes Aurora secondary cluster |
| T+160s | DNS TTL expires, traffic flows to secondary |
| T+180-300s | Full recovery confirmed |

### Data Durability

- Aurora Global Database: **< 1 second cross-region replication lag** (typically < 100ms)
- Transaction idempotency keys cached in Redis AND enforced at database level
- All transactions include source region tagging for audit trail

## Key Design Decisions

| Decision | Choice | Alternative Considered | Rationale |
|---|---|---|---|
| DR Pattern | Active-Passive | Active-Active | Financial transactions require single-writer for consistency |
| Database | Aurora Global DB | DynamoDB Global Tables | ACID compliance required for financial transactions |
| Failover | Automated Lambda | Manual runbook | 5-minute RTO impossible with human-in-the-loop |
| DNS | Route53 Failover | Global Accelerator | Sufficient for our RTO; 60% lower cost |
| Regions | 3 regions | 2 regions | Tertiary provides protection against cascading failures |
| IaC | Terraform modules | CloudFormation | Multi-region, multi-provider support |

## CI/CD Pipeline

```
Push to main
     │
     ▼
┌─────────────┐    ┌──────────────┐    ┌────────────────┐
│  Lint & Test │───►│ Terraform    │───►│ Build & Scan   │
│  (Python)    │    │ Validate     │    │ (Docker+Trivy) │
└─────────────┘    └──────────────┘    └────────────────┘
                                              │
                                              ▼
                                   ┌─────────────────────┐
                                   │ Push to ECR          │
                                   │ (3 regions parallel) │
                                   └─────────────────────┘
                                              │
                          ┌───────────────────┼───────────────────┐
                          ▼                   ▼                   ▼
                   ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
                   │ Deploy      │───►│ Deploy      │───►│ Deploy      │
                   │ us-east-1   │    │ us-west-2   │    │ eu-west-1   │
                   │ (Primary)   │    │ (Secondary) │    │ (Tertiary)  │
                   └─────────────┘    └─────────────┘    └─────────────┘
                        │
                        ▼
                   Smoke Tests
                   (auto-rollback
                    on failure)
```

## Monitoring & Observability

### What's Monitored

| Metric | Alert Threshold | Severity |
|---|---|---|
| Region health status | == 0 (unhealthy) | Critical (triggers failover) |
| HTTP error rate | > 0.1% (SLO violation) | Critical |
| P99 latency | > 1 second | Warning |
| Transaction failure rate | > 5% | Critical |
| Aurora replication lag | > 60 seconds | Critical (RPO at risk) |
| Failover events | > 0 in 5 min | Critical (informational) |
| Failover flapping | > 2 in 1 hour | Page |
| DB connection pool | > 90% utilized | Warning |

### Grafana Dashboard

The multi-region DR dashboard provides:
- Real-time region health status (traffic-light display)
- Transactions per second by region
- Error rate by region
- Latency percentiles (P50/P95/P99)
- Failover event timeline
- Database connection pool utilization

## Cost Estimation

| Resource | Per Region/Month | × 3 Regions | Notes |
|---|---|---|---|
| EKS Cluster | $73 | $219 | Control plane |
| EC2 (3× m6i.xlarge) | $432 | $1,296 | Primary runs 3, secondary/tertiary run 2 |
| Aurora (db.r6g.xlarge) | $525 | $1,575 | 2 instances primary, 1 each secondary/tertiary |
| NAT Gateway | $96 | $288 | 3 AZs per region |
| CloudFront | - | $150 | Global distribution |
| Route53 | - | $25 | Health checks + DNS |
| Lambda | - | $5 | Failover function |
| Data Transfer | - | $200 | Cross-region replication |
| **Total** | | **~$3,758/mo** | Production estimate |

> **Cost optimization**: Secondary/tertiary regions run smaller node groups. Consider Reserved Instances or Savings Plans for 40-60% savings on steady-state compute.

## What I Learned

- **Aurora Global Database** has remarkably low replication lag (< 100ms typical), making it ideal for multi-region DR where RPO < 1 minute is required. The trade-off is that promoting a secondary requires detaching it from the global cluster, which is irreversible — re-establishing the global cluster requires creating a new one.

- **Route53 failover routing** combined with health checks provides a simple yet effective DR mechanism. The key insight is that the health check interval (10s) × failure threshold (3) determines your minimum detection time — important for RTO calculations.

- **Automated failover via Lambda** dramatically reduces RTO compared to manual runbooks, but introduces the risk of false-positive failovers. Building in multi-signal validation (not just the alarm trigger) and flapping detection is essential.

- **Kustomize overlays per region** is the cleanest way to manage multi-region Kubernetes deployments. Each region gets its own image registry, resource allocations, and configuration while sharing the same base manifests.

- **Weekly DR drills** are non-negotiable for production DR. Without testing, you can't trust your failover. The automated DR test script simulates failures and validates the entire failover chain end-to-end.

## Connect With Me

- LinkedIn: [linkedin.com/in/mpathak7](https://www.linkedin.com/in/mpathak7/)
- GitHub: [github.com/maharshi97](https://github.com/maharshi97)

## License

MIT
