import json

import pytest
from app import build_stacks
from aws_cdk import App
from aws_cdk.assertions import Template


@pytest.mark.parametrize("stage", ["test", "prod"])
def test_security_controls(stage):
    foundation, operations, application = (
        Template.from_stack(stack) for stack in build_stacks(App(), stage, "test-image")
    )
    foundation.has_resource_properties(
        "AWS::EC2::FlowLog",
        {
            "TrafficType": "ALL" if stage == "prod" else "REJECT",
            "LogDestinationType": "cloud-watch-logs",
        },
    )
    foundation.has_resource_properties(
        "AWS::ECS::Cluster",
        {
            "ClusterSettings": [
                {"Name": "containerInsights", "Value": "enabled" if stage == "prod" else "disabled"}
            ]
        },
    )

    for stack in (operations, application):
        (task,) = stack.find_resources("AWS::ECS::TaskDefinition").values()
        (container,) = task["Properties"]["ContainerDefinitions"]
        env = {item["Name"]: item["Value"] for item in container["Environment"]}
        assert set(env) == {
            "DATABASE_URL",
            "PGHOST",
            "PGPORT",
            "PGDATABASE",
            "PGSSLMODE",
            "PGSSLROOTCERT",
        }
        assert env["DATABASE_URL"] == "postgresql+psycopg://"
        assert "EndpointPort" in json.dumps(env["PGPORT"])
        assert "ApiCredentials" in json.dumps(container["Secrets"])
        if stack is application:
            assert "DatabaseSecret" not in json.dumps(stack.to_json())
        s3 = []
        for policy in stack.find_resources("AWS::IAM::Policy").values():
            for grant in policy["Properties"]["PolicyDocument"]["Statement"]:
                if grant["Resource"] == "*":
                    assert grant["Action"] == "ecr:GetAuthorizationToken"
                if "s3:" in str(grant["Action"]):
                    s3.append(grant)
        if stack is application:
            assert not s3
        else:
            (grant,) = s3
            assert grant["Action"] == "s3:GetObject"
            assert sorted(r["Fn::Join"][1][-1] for r in grant["Resource"]) == [
                "/seed/consumers.json",
                "/seed/sources.json",
            ]
