from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecr as ecr
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_logs as logs
from aws_cdk import aws_rds as rds
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_secretsmanager as secretsmanager
from constructs import Construct
from settings import EnvironmentConfig

from stacks.security import acknowledge


class FoundationStack(Stack):
    def __init__(
        self, scope: Construct, construct_id: str, config: EnvironmentConfig, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.vpc = ec2.Vpc(
            self,
            "Vpc",
            max_azs=2,
            nat_gateways=config.nat_gateways,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="public",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=24,
                ),
                ec2.SubnetConfiguration(
                    name="application",
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                    cidr_mask=24,
                ),
                ec2.SubnetConfiguration(
                    name="database",
                    subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                    cidr_mask=24,
                ),
            ],
        )

        production = config.name == "prod"
        flow_logs = logs.LogGroup(
            self,
            "VpcFlowLogs",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=config.removal_policy,
        )
        self.vpc.add_flow_log(
            "FlowLog",
            destination=ec2.FlowLogDestination.to_cloud_watch_logs(flow_logs),
            traffic_type=ec2.FlowLogTrafficType.ALL
            if production
            else ec2.FlowLogTrafficType.REJECT,
        )

        self.api_security_group = ec2.SecurityGroup(self, "ApiSecurityGroup", vpc=self.vpc)

        self.operations_security_group = ec2.SecurityGroup(
            self, "OperationsSecurityGroup", vpc=self.vpc
        )

        self.link_security_group = ec2.SecurityGroup(
            self, "VpcLinkSecurityGroup", vpc=self.vpc, allow_all_outbound=False
        )

        database_security_group = ec2.SecurityGroup(
            self, "DatabaseSecurityGroup", vpc=self.vpc, allow_all_outbound=False
        )

        self.link_security_group.add_egress_rule(self.api_security_group, ec2.Port.tcp(8000))
        self.link_security_group.add_ingress_rule(self.api_security_group, ec2.Port.tcp(8000))

        for security_group in (self.api_security_group, self.operations_security_group):
            database_security_group.add_ingress_rule(security_group, ec2.Port.tcp(5432))

        self.database = rds.DatabaseInstance(
            self,
            "Database",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.VER_17,
            ),
            instance_type=ec2.InstanceType(f"t4g.{config.database_size}"),
            vpc=self.vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
            security_groups=[database_security_group],
            database_name="power_grid",
            credentials=rds.Credentials.from_generated_secret("grid_admin"),
            allocated_storage=20,
            storage_encrypted=True,
            publicly_accessible=False,
            multi_az=config.multi_az,
            backup_retention=Duration.days(config.backup_days),
            deletion_protection=config.deletion_protection,
            removal_policy=config.removal_policy,
            delete_automated_backups=config.name == "test",
            auto_minor_version_upgrade=True,
        )

        self.api_secret = secretsmanager.Secret(
            self,
            "ApiCredentials",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"username":"grid_app"}',
                generate_string_key="password",
                password_length=40,
                exclude_punctuation=True,
            ),
            removal_policy=config.removal_policy,
        )
        for secret in (self.database.node.find_child("Secret"), self.api_secret):
            acknowledge(
                secret,
                "SMG4",
                "Rotation deferred until ECS tasks refresh credentials or redeploy on rotation.",
            )
        acknowledge(
            self.database,
            "RDS11",
            "PostgreSQL is isolated and only accepts connections from API and operations groups.",
        )
        if not production:
            acknowledge(
                self.database,
                "RDS3",
                "Single-AZ reduces disposable test costs. Production uses Multi-AZ.",
            )
            acknowledge(self.database, "RDS10", "Disposable test database supports teardown.")

        self.repository = ecr.Repository(
            self,
            "Repository",
            repository_name=f"power-grid-{config.name}",
            image_scan_on_push=True,
            image_tag_mutability=ecr.TagMutability.IMMUTABLE,
            encryption=ecr.RepositoryEncryption.AES_256,
            removal_policy=config.removal_policy,
            empty_on_delete=config.name == "test",
        )

        self.cluster = ecs.Cluster(
            self,
            "Cluster",
            vpc=self.vpc,
            cluster_name=f"power-grid-{config.name}",
            container_insights_v2=ecs.ContainerInsights.ENABLED
            if production
            else ecs.ContainerInsights.DISABLED,
        )

        if not production:
            acknowledge(
                self.cluster, "ECS4", "Test keeps application logs without paid Container Insights."
            )

        self.import_bucket = s3.Bucket(
            self,
            "ImportBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            versioned=config.name == "prod",
            removal_policy=config.removal_policy,
        )

        acknowledge(
            self.import_bucket,
            "S1",
            "Private bucket for non-sensitive seed files only. Reassess before expanding use.",
        )

        CfnOutput(
            self,
            "RepositoryUri",
            value=self.repository.repository_uri,
        )
        CfnOutput(
            self,
            "ClusterName",
            value=self.cluster.cluster_name,
        )
        CfnOutput(
            self,
            "ImportBucketName",
            value=self.import_bucket.bucket_name,
        )
        CfnOutput(
            self,
            "OperationsSecurityGroupId",
            value=self.operations_security_group.security_group_id,
        )
        CfnOutput(
            self,
            "ApplicationSubnetIds",
            value=",".join(subnet.subnet_id for subnet in self.vpc.private_subnets),
        )
