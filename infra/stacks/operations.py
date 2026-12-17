from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_iam as iam
from constructs import Construct
from settings import EnvironmentConfig

from stacks.foundation import FoundationStack
from stacks.tasks import add_container, create_task


class OperationsStack(Stack):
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

        add_container(
            self,
            task,
            foundation,
            config,
            image_tag,
            operations=True,
            command=["python", "scripts/migrate.py"],
        )

        task.add_to_task_role_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject"],
                resources=[
                    foundation.import_bucket.arn_for_objects(key)
                    for key in ("seed/sources.json", "seed/consumers.json")
                ],
            )
        )

        CfnOutput(self, "OperationsTaskDefinition", value=task.task_definition_arn)
