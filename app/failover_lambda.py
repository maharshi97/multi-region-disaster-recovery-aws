"""AWS Lambda handler for automated DR failover triggered by CloudWatch alarms."""

import json
import os
import time
from datetime import datetime, timezone

import boto3

route53 = boto3.client("route53")
rds = boto3.client("rds")
sns = boto3.client("sns")
cloudwatch = boto3.client("cloudwatch")

HOSTED_ZONE_ID = os.environ.get("HOSTED_ZONE_ID")
GLOBAL_CLUSTER_ID = os.environ.get("GLOBAL_CLUSTER_ID")
API_DOMAIN = os.environ.get("API_DOMAIN", "api.fintech-dr.example.com")
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN")

REGION_CONFIG = {
    "us-east-1": {
        "name": "primary",
        "alb_dns": os.environ.get("PRIMARY_ALB_DNS", ""),
        "alb_zone_id": os.environ.get("PRIMARY_ALB_ZONE_ID", ""),
        "cluster_arn": os.environ.get("PRIMARY_CLUSTER_ARN", ""),
    },
    "us-west-2": {
        "name": "secondary",
        "alb_dns": os.environ.get("SECONDARY_ALB_DNS", ""),
        "alb_zone_id": os.environ.get("SECONDARY_ALB_ZONE_ID", ""),
        "cluster_arn": os.environ.get("SECONDARY_CLUSTER_ARN", ""),
    },
    "eu-west-1": {
        "name": "tertiary",
        "alb_dns": os.environ.get("TERTIARY_ALB_DNS", ""),
        "alb_zone_id": os.environ.get("TERTIARY_ALB_ZONE_ID", ""),
        "cluster_arn": os.environ.get("TERTIARY_CLUSTER_ARN", ""),
    },
}


def handler(event, context):
    """
    Lambda handler invoked by CloudWatch Alarm via SNS.

    Flow:
    1. Parse alarm details to identify which region is unhealthy
    2. Determine the best failover target
    3. Update Route53 records
    4. Promote Aurora replica if primary DB is affected
    5. Send notification
    """
    print(f"Failover Lambda triggered: {json.dumps(event)}")
    timestamp = datetime.now(timezone.utc).isoformat()

    try:
        # Parse SNS message from CloudWatch alarm
        sns_message = json.loads(event["Records"][0]["Sns"]["Message"])
        alarm_name = sns_message.get("AlarmName", "")
        alarm_description = sns_message.get("AlarmDescription", "")
        new_state = sns_message.get("NewStateValue", "")
        region_in_alarm = sns_message.get("Region", os.environ.get("AWS_REGION"))

        print(f"Alarm: {alarm_name}, State: {new_state}, Region: {region_in_alarm}")

        if new_state != "ALARM":
            print("Not an ALARM state, skipping failover")
            return {"statusCode": 200, "body": "Alarm resolved, no action needed"}

        # Identify the failed region
        failed_region = _identify_failed_region(alarm_name, region_in_alarm)
        if not failed_region:
            print(f"Could not identify failed region from alarm: {alarm_name}")
            return {"statusCode": 400, "body": "Cannot identify failed region"}

        # Find best failover target
        target_region = _find_failover_target(failed_region)
        if not target_region:
            _send_notification(
                f"CRITICAL: All regions unhealthy, manual intervention required",
                {"event": "failover_blocked", "reason": "no healthy targets", "timestamp": timestamp},
            )
            return {"statusCode": 500, "body": "No healthy failover target available"}

        print(f"Initiating failover: {failed_region} -> {target_region}")

        # Step 1: Update Route53 to point to the new primary
        _update_route53(failed_region, target_region)

        # Step 2: If primary region failed, promote Aurora replica
        primary_region = os.environ.get("PRIMARY_REGION", "us-east-1")
        if failed_region == primary_region:
            _promote_aurora_replica(target_region)

        # Step 3: Send notification
        failover_details = {
            "event": "failover_completed",
            "from_region": failed_region,
            "to_region": target_region,
            "trigger_alarm": alarm_name,
            "timestamp": timestamp,
            "rto_seconds": 0,  # Will be calculated
        }
        _send_notification(
            f"DR FAILOVER COMPLETED: {failed_region} -> {target_region}",
            failover_details,
        )

        # Step 4: Put custom metric for tracking
        cloudwatch.put_metric_data(
            Namespace="FinTech/DR",
            MetricData=[
                {
                    "MetricName": "FailoverEvents",
                    "Dimensions": [
                        {"Name": "FromRegion", "Value": failed_region},
                        {"Name": "ToRegion", "Value": target_region},
                    ],
                    "Timestamp": datetime.now(timezone.utc),
                    "Value": 1,
                    "Unit": "Count",
                }
            ],
        )

        return {"statusCode": 200, "body": json.dumps(failover_details)}

    except Exception as e:
        print(f"Failover failed: {str(e)}")
        _send_notification(
            f"CRITICAL: Failover Lambda failed - {str(e)}",
            {"event": "failover_failed", "error": str(e), "timestamp": timestamp},
        )
        raise


def _identify_failed_region(alarm_name: str, default_region: str) -> str | None:
    """Identify the failed region from the alarm name."""
    for region in REGION_CONFIG:
        if region in alarm_name or REGION_CONFIG[region]["name"] in alarm_name:
            return region
    return default_region


def _find_failover_target(failed_region: str) -> str | None:
    """Find the best healthy region to fail over to."""
    priority = ["us-east-1", "us-west-2", "eu-west-1"]
    for region in priority:
        if region != failed_region:
            if _is_region_healthy(region):
                return region
    return None


def _is_region_healthy(region: str) -> bool:
    """Check if a region is healthy via Route53 health checks."""
    try:
        health_checks = route53.list_health_checks()
        for hc in health_checks.get("HealthChecks", []):
            tags_response = route53.list_tags_for_resource(
                ResourceType="healthcheck",
                ResourceId=hc["Id"],
            )
            tags = {t["Key"]: t["Value"] for t in tags_response.get("ResourceTagSet", {}).get("Tags", [])}
            if tags.get("Region") == region:
                status = route53.get_health_check_status(HealthCheckId=hc["Id"])
                checkers = status.get("HealthCheckObservations", [])
                healthy_count = sum(
                    1 for c in checkers
                    if c.get("StatusReport", {}).get("Status", "").startswith("Success")
                )
                return healthy_count > len(checkers) / 2
        return True  # If no health check found, assume healthy
    except Exception as e:
        print(f"Health check failed for {region}: {e}")
        return False


def _update_route53(failed_region: str, target_region: str):
    """Update Route53 weighted/failover records."""
    target_config = REGION_CONFIG[target_region]

    print(f"Updating Route53: {API_DOMAIN} -> {target_config['alb_dns']}")

    route53.change_resource_record_sets(
        HostedZoneId=HOSTED_ZONE_ID,
        ChangeBatch={
            "Comment": f"DR failover from {failed_region} to {target_region}",
            "Changes": [
                {
                    "Action": "UPSERT",
                    "ResourceRecordSet": {
                        "Name": API_DOMAIN,
                        "Type": "A",
                        "SetIdentifier": f"failover-primary",
                        "Failover": "PRIMARY",
                        "AliasTarget": {
                            "HostedZoneId": target_config["alb_zone_id"],
                            "DNSName": target_config["alb_dns"],
                            "EvaluateTargetHealth": True,
                        },
                    },
                }
            ],
        },
    )
    print(f"Route53 updated successfully to {target_region}")


def _promote_aurora_replica(target_region: str):
    """Promote Aurora Global Database secondary cluster to standalone."""
    target_cluster_arn = REGION_CONFIG[target_region]["cluster_arn"]

    if not target_cluster_arn or not GLOBAL_CLUSTER_ID:
        print("Aurora promotion skipped: missing cluster ARN or global cluster ID")
        return

    print(f"Promoting Aurora replica in {target_region}: {target_cluster_arn}")

    try:
        rds.remove_from_global_cluster(
            GlobalClusterIdentifier=GLOBAL_CLUSTER_ID,
            DbClusterIdentifier=target_cluster_arn,
        )
        print(f"Aurora replica promoted in {target_region}")
    except rds.exceptions.InvalidDBClusterStateFault:
        print(f"Cluster {target_cluster_arn} is already a standalone cluster")
    except Exception as e:
        print(f"Aurora promotion failed: {e}")
        raise


def _send_notification(subject: str, details: dict):
    """Send failover notification via SNS."""
    if not SNS_TOPIC_ARN:
        print(f"SNS notification skipped (no topic ARN): {subject}")
        return

    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=subject[:100],
            Message=json.dumps(details, indent=2),
        )
        print(f"SNS notification sent: {subject}")
    except Exception as e:
        print(f"SNS notification failed: {e}")
