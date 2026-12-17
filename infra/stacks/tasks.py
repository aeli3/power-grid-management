from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_logs as logs
from constructs import Construct
from settings import EnvironmentConfig

from stacks.foundation import FoundationStack


def create_task(
    scope: Construct, foundation: FoundationStack, config: EnvironmentConfig, image_tag: str
) -> ecs.FargateTaskDefinition:
    task = ecs.FargateTaskDefinition(
        scope,
        "TaskDefinition",
        cpu=config.cpu,
        memory_limit_mib=config.memory,
        runtime_platform=ecs.RuntimePlatform(
            cpu_architecture=ecs.CpuArchitecture.X86_64,
            operating_system_family=ecs.OperatingSystemFamily.LINUX,
        ),
    )

    return task


def add_container(
    scope: Construct,
    task: ecs.FargateTaskDefinition,
    foundation: FoundationStack,
    config: EnvironmentConfig,
    image_tag: str,
    **kwargs,
) -> ecs.ContainerDefinition:
    secret = foundation.database.secret

    if secret is None:
        raise ValueError("Database secret is required")

    log_group = logs.LogGroup(
        scope,
        "ContainerLogs",
        retention=logs.RetentionDays.ONE_WEEK,
        removal_policy=config.removal_policy,
    )

    return task.add_container(
        "app",
        container_name="app",
        image=ecs.ContainerImage.from_ecr_repository(foundation.repository, image_tag),
        logging=ecs.LogDrivers.aws_logs(stream_prefix="power-grid", log_group=log_group),
        environment={
            "DATABASE_URL": "postgresql+psycopg://",
            "PGHOST": foundation.database.db_instance_endpoint_address,
            "PGPORT": "5432",
            "PGDATABASE": "power_grid",
            "PGSSLMODE": "verify-full",
            "PGSSLROOTCERT": "/app/certs/rds-global-bundle.pem",
        },
        secrets={
            "PGUSER": ecs.Secret.from_secrets_manager(secret, "username"),
            "PGPASSWORD": ecs.Secret.from_secrets_manager(secret, "password"),
        },
        **kwargs,
    )
