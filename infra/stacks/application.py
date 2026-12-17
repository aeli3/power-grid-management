import json

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_logs as logs
from aws_cdk import aws_servicediscovery as discovery
from aws_cdk.aws_apigatewayv2_authorizers import HttpIamAuthorizer
from aws_cdk.aws_apigatewayv2_integrations import HttpServiceDiscoveryIntegration
from constructs import Construct
from settings import EnvironmentConfig

from stacks.foundation import FoundationStack
from stacks.tasks import add_container, create_task


class ApplicationStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        foundation: FoundationStack,
        config: EnvironmentConfig,
        image_tag: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        task = create_task(self, foundation, config, image_tag)

        container = add_container(
            self,
            task,
            foundation,
            config,
            image_tag,
            port_mappings=[ecs.PortMapping(container_port=8000)],
            health_check=ecs.HealthCheck(
                command=[
                    "CMD",
                    "python",
                    "-c",
                    (
                        "import urllib.request; "
                        "urllib.request.urlopen("
                        "'http://localhost:8000/health/live', "
                        "timeout=3)"
                    ),
                ],
                interval=Duration.seconds(30),
                timeout=Duration.seconds(5),
                retries=3,
                start_period=Duration.seconds(30),
            ),
        )

        namespace = discovery.PrivateDnsNamespace(
            self,
            "Namespace",
            name=f"{config.name}.power-grid.internal",
            vpc=foundation.vpc,
        )

        service = ecs.FargateService(
            self,
            "Service",
            service_name=f"power-grid-api-{config.name}",
            cluster=foundation.cluster,
            task_definition=task,
            desired_count=config.desired_count,
            assign_public_ip=False,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[foundation.api_security_group],
            circuit_breaker=ecs.DeploymentCircuitBreaker(
                rollback=True,
            ),
            min_healthy_percent=100,
            max_healthy_percent=200,
            cloud_map_options=ecs.CloudMapOptions(
                name="api",
                cloud_map_namespace=namespace,
                dns_record_type=discovery.DnsRecordType.SRV,
                container=container,
                container_port=8000,
                dns_ttl=Duration.seconds(10),
            ),
        )

        vpc_link = apigw.VpcLink(
            self,
            "VpcLink",
            vpc=foundation.vpc,
            subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            security_groups=[foundation.link_security_group],
        )

        cloud_map_service = service.cloud_map_service

        if cloud_map_service is None:
            raise ValueError("Cloud Map service is required")

        integration = HttpServiceDiscoveryIntegration(
            "GridIntegration",
            cloud_map_service,
            vpc_link=vpc_link,
        )

        api = apigw.HttpApi(
            self,
            "Api",
            api_name=f"power-grid-{config.name}",
            default_authorizer=HttpIamAuthorizer(),
            default_integration=integration,
            create_default_stage=False,
        )

        access_logs = logs.LogGroup(
            self,
            "ApiAccessLogs",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=config.removal_policy,
        )

        apigw.CfnStage(
            self,
            "DefaultStage",
            api_id=api.api_id,
            stage_name="$default",
            auto_deploy=True,
            default_route_settings=apigw.CfnStage.RouteSettingsProperty(
                throttling_burst_limit=20,
                throttling_rate_limit=10,
            ),
            access_log_settings=apigw.CfnStage.AccessLogSettingsProperty(
                destination_arn=access_logs.log_group_arn,
                format=json.dumps(
                    {
                        "requestId": "$context.requestId",
                        "method": "$context.httpMethod",
                        "route": "$context.routeKey",
                        "status": "$context.status",
                        "responseLength": "$context.responseLength",
                    }
                ),
            ),
        )

        CfnOutput(
            self,
            "ApiEndpoint",
            value=api.api_endpoint,
        )

        CfnOutput(
            self,
            "ServiceName",
            value=service.service_name,
        )
