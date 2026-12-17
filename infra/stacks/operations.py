from aws_cdk import CfnOutput, Stack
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
            self, task, foundation, config, image_tag, command=["alembic", "upgrade", "head"]
        )

        foundation.import_bucket.grant_read(task.task_role, "seed/*")

        CfnOutput(self, "OperationsTaskDefinition", value=task.task_definition_arn)
