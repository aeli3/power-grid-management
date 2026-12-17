from dataclasses import dataclass

from aws_cdk import RemovalPolicy


@dataclass(frozen=True)
class EnvironmentConfig:
    name: str
    desired_count: int
    cpu: int
    memory: int
    nat_gateways: int
    database_size: int
    multi_az: bool
    backup_days: int
    deletion_protection: bool
    removal_policy: RemovalPolicy


ENVIRONMENTS = {
    "test": EnvironmentConfig(
        name="test",
        desired_count=1,
        cpu=256,
        memory=512,
        nat_gateways=1,
        database_size="micro",
        multi_az=False,
        backup_days=1,
        deletion_protection=False,
        removal_policy=RemovalPolicy.DESTROY,
    ),
    "prod": EnvironmentConfig(
        name="prod",
        desired_count=2,
        cpu=512,
        memory=1024,
        nat_gateways=2,
        database_size="small",
        multi_az=True,
        backup_days=7,
        deletion_protection=True,
        removal_policy=RemovalPolicy.RETAIN,
    ),
}
