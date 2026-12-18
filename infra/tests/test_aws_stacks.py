import pytest
from app import build_stacks
from aws_cdk import App
from aws_cdk.assertions import Match, Template


@pytest.mark.parametrize("environment", ["test", "prod"])
def test_database_security(environment: str) -> None:
    foundation, _, _ = build_stacks(App(), environment, "test-image")

    template = Template.from_stack(foundation)

    template.has_resource_properties(
        "AWS::RDS::DBInstance",
        {
            "Engine": "postgres",
            "StorageEncrypted": True,
            "PubliclyAccessible": False,
            "MultiAZ": environment == "prod",
            "DeletionProtection": environment == "prod",
        },
    )


@pytest.mark.parametrize("environment", ["test", "prod"])
def test_private_fargate_service(environment: str) -> None:
    _, _, application = build_stacks(App(), environment, "test-image")

    template = Template.from_stack(application)

    template.has_resource_properties(
        "AWS::ECS::Service",
        {
            "DesiredCount": 2 if environment == "prod" else 1,
            "LaunchType": "FARGATE",
            "NetworkConfiguration": {
                "AwsvpcConfiguration": {
                    "AssignPublicIp": "DISABLED",
                },
            },
        },
    )


def test_api_requires_iam_authentication() -> None:
    _, _, application = build_stacks(App(), "test", "test-image")

    template = Template.from_stack(application)

    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route",
        {
            "AuthorizationType": "AWS_IAM",
            "RouteKey": "$default",
        },
    )

    template.has_resource_properties(
        "AWS::ApiGatewayV2::Integration",
        {
            "ConnectionType": "VPC_LINK",
        },
    )


def test_no_load_balancer() -> None:
    _, _, application = build_stacks(App(), "test", "test-image")

    template = Template.from_stack(application)

    template.resource_count_is(
        "AWS::ElasticLoadBalancingV2::LoadBalancer",
        0,
    )


def test_database_password_uses_secrets_manager() -> None:
    _, _, application = build_stacks(App(), "test", "test-image")

    template = Template.from_stack(application)

    template.has_resource_properties(
        "AWS::ECS::TaskDefinition",
        {
            "ContainerDefinitions": Match.array_with(
                [
                    Match.object_like(
                        {
                            "Secrets": Match.array_with(
                                [
                                    Match.object_like(
                                        {
                                            "Name": "PGPASSWORD",
                                            "ValueFrom": Match.any_value(),
                                        }
                                    ),
                                ]
                            ),
                        }
                    ),
                ]
            ),
        },
    )


def test_ecr_immutable_images() -> None:
    foundation, _, _ = build_stacks(App(), "test", "test-image")

    template = Template.from_stack(foundation)

    template.has_resource_properties(
        "AWS::ECR::Repository",
        {
            "ImageTagMutability": "IMMUTABLE",
            "ImageScanningConfiguration": {
                "ScanOnPush": True,
            },
        },
    )
