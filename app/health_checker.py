"""Multi-region health checker and failover coordinator."""

import time
import json
from datetime import datetime, timezone

import boto3
import structlog
from prometheus_client import Counter, Histogram

from config import get_settings

logger = structlog.get_logger()
settings = get_settings()

HEALTH_CHECK_LATENCY = Histogram(
    "region_health_check_latency_seconds",
    "Latency of cross-region health checks",
    ["target_region"],
)
HEALTH_CHECK_FAILURES = Counter(
    "region_health_check_failures_total",
    "Total health check failures by region",
    ["target_region"],
)


class RegionHealthChecker:
    """Checks health of all regions and coordinates failover decisions."""

    def __init__(self):
        self.regions = {
            "primary": settings.aws_primary_region,
            "secondary": settings.aws_secondary_region,
            "tertiary": settings.aws_tertiary_region,
        }
        self.failure_counts: dict[str, int] = {r: 0 for r in self.regions.values()}
        self.threshold = settings.failover_threshold
        self.sns_client = boto3.client("sns", region_name=settings.aws_region)

    def check_region_health(self, region: str) -> dict:
        """Check the health of a specific region's services."""
        import httpx

        results = {
            "region": region,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "services": {},
            "overall": "healthy",
        }

        # Check API health endpoint
        try:
            start = time.perf_counter()
            # In production, this URL would be the region's internal ALB endpoint
            response = httpx.get(
                f"https://api-{region}.example.com/health",
                timeout=5.0,
            )
            latency = time.perf_counter() - start
            HEALTH_CHECK_LATENCY.labels(target_region=region).observe(latency)

            if response.status_code == 200:
                results["services"]["api"] = {
                    "status": "healthy",
                    "latency_ms": round(latency * 1000, 2),
                }
            else:
                results["services"]["api"] = {"status": "unhealthy", "code": response.status_code}
                results["overall"] = "unhealthy"
        except Exception as e:
            results["services"]["api"] = {"status": "unreachable", "error": str(e)}
            results["overall"] = "unhealthy"
            HEALTH_CHECK_FAILURES.labels(target_region=region).inc()

        return results

    def evaluate_failover(self, health_results: dict) -> dict | None:
        """Evaluate whether failover is needed based on health check results."""
        region = health_results["region"]

        if health_results["overall"] == "unhealthy":
            self.failure_counts[region] = self.failure_counts.get(region, 0) + 1
            logger.warning(
                "region_health_degraded",
                region=region,
                failure_count=self.failure_counts[region],
                threshold=self.threshold,
            )

            if self.failure_counts[region] >= self.threshold:
                return self._initiate_failover(region)
        else:
            if self.failure_counts.get(region, 0) > 0:
                logger.info("region_recovered", region=region)
            self.failure_counts[region] = 0

        return None

    def _initiate_failover(self, failed_region: str) -> dict:
        """Initiate failover from the failed region to the next healthy one."""
        region_priority = [
            self.regions["primary"],
            self.regions["secondary"],
            self.regions["tertiary"],
        ]

        target_region = None
        for region in region_priority:
            if region != failed_region and self.failure_counts.get(region, 0) < self.threshold:
                target_region = region
                break

        if not target_region:
            logger.critical("all_regions_unhealthy", msg="No healthy region available for failover")
            return {
                "action": "failover_blocked",
                "reason": "No healthy regions available",
                "failed_region": failed_region,
            }

        failover_event = {
            "action": "failover_initiated",
            "from_region": failed_region,
            "to_region": target_region,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reason": f"Region {failed_region} failed {self.failure_counts[failed_region]} consecutive health checks",
        }

        logger.critical(
            "failover_initiated",
            from_region=failed_region,
            to_region=target_region,
        )

        # Publish failover event to SNS for cross-region coordination
        if settings.sns_failover_topic_arn:
            try:
                self.sns_client.publish(
                    TopicArn=settings.sns_failover_topic_arn,
                    Subject=f"FAILOVER: {failed_region} -> {target_region}",
                    Message=json.dumps(failover_event),
                    MessageAttributes={
                        "event_type": {"DataType": "String", "StringValue": "failover"},
                        "from_region": {"DataType": "String", "StringValue": failed_region},
                        "to_region": {"DataType": "String", "StringValue": target_region},
                    },
                )
            except Exception as e:
                logger.error("sns_publish_failed", error=str(e))

        return failover_event


class FailoverCoordinator:
    """Coordinates the actual failover steps: DNS, database promotion, etc."""

    def __init__(self):
        self.route53 = boto3.client("route53", region_name=settings.aws_region)
        self.rds = boto3.client("rds", region_name=settings.aws_region)

    def update_dns_failover(self, hosted_zone_id: str, record_name: str, target_region: str):
        """Update Route53 to point to the new primary region."""
        logger.info("updating_dns", record=record_name, target_region=target_region)

        try:
            self.route53.change_resource_record_sets(
                HostedZoneId=hosted_zone_id,
                ChangeBatch={
                    "Comment": f"Failover to {target_region}",
                    "Changes": [
                        {
                            "Action": "UPSERT",
                            "ResourceRecordSet": {
                                "Name": record_name,
                                "Type": "A",
                                "SetIdentifier": f"failover-{target_region}",
                                "Failover": "PRIMARY",
                                "AliasTarget": {
                                    "HostedZoneId": hosted_zone_id,
                                    "DNSName": f"alb-{target_region}.example.com",
                                    "EvaluateTargetHealth": True,
                                },
                            },
                        }
                    ],
                },
            )
            logger.info("dns_updated", target_region=target_region)
        except Exception as e:
            logger.error("dns_update_failed", error=str(e))
            raise

    def promote_aurora_replica(self, global_cluster_id: str, target_cluster_arn: str):
        """Promote Aurora secondary cluster to primary (detach from global cluster)."""
        logger.info(
            "promoting_aurora_replica",
            global_cluster=global_cluster_id,
            target_cluster=target_cluster_arn,
        )

        try:
            self.rds.remove_from_global_cluster(
                GlobalClusterIdentifier=global_cluster_id,
                DbClusterIdentifier=target_cluster_arn,
            )
            logger.info("aurora_replica_promoted", cluster=target_cluster_arn)
        except Exception as e:
            logger.error("aurora_promotion_failed", error=str(e))
            raise
