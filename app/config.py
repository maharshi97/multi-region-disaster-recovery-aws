"""Application configuration with environment-aware settings."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Multi-region aware application settings."""

    app_name: str = "fintech-transaction-api"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False

    # Region configuration
    aws_region: str = "us-east-1"
    aws_primary_region: str = "us-east-1"
    aws_secondary_region: str = "us-west-2"
    aws_tertiary_region: str = "eu-west-1"

    # Database - Aurora Global Database
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "fintech_transactions"
    db_user: str = "app_user"
    db_password: str = ""
    db_pool_size: int = 20
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_read_replica_host: str = ""

    # Redis - ElastiCache Global Datastore
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0
    redis_ssl: bool = False

    # SNS for cross-region event propagation
    sns_failover_topic_arn: str = ""
    sns_transaction_topic_arn: str = ""

    # Health check
    health_check_interval: int = 10
    failover_threshold: int = 3

    # Rate limiting
    rate_limit_requests: int = 1000
    rate_limit_window: int = 60

    # Encryption
    kms_key_id: str = ""
    encryption_enabled: bool = True

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def read_replica_url(self) -> str:
        host = self.db_read_replica_host or self.db_host
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{host}:{self.db_port}/{self.db_name}"
        )

    class Config:
        env_file = ".env"
        env_prefix = "FINTECH_"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
