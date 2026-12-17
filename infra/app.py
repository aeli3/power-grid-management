from aws_cdk import App, Environment, Tags, Validations
from cdk_nag import AwsSolutionsChecks
from settings import ENVIRONMENTS
from stacks.application import ApplicationStack
from stacks.foundation import FoundationStack
from stacks.operations import OperationsStack


def build_stacks(
    app: App,
    environment: str,
    image_tag: str,
) -> tuple[FoundationStack, OperationsStack, ApplicationStack]:
    config = ENVIRONMENTS[environment]
    prefix = f"PowerGrid-{environment}"

    env = Environment(region="eu-central-1")

    foundation = FoundationStack(
        app,
        f"{prefix}-Foundation",
        config=config,
        env=env,
        termination_protection=environment == "prod",
    )

    operations = OperationsStack(
        app,
        f"{prefix}-Operations",
        foundation=foundation,
        config=config,
        image_tag=image_tag,
        env=env,
    )

    application = ApplicationStack(
        app,
        f"{prefix}-Application",
        foundation=foundation,
        config=config,
        image_tag=image_tag,
        env=env,
    )

    for stack in (foundation, operations, application):
        Tags.of(stack).add("Project", "PowerGrid")
        Tags.of(stack).add("Environment", environment)
        Tags.of(stack).add("ManagedBy", "CDK")

    return foundation, operations, application


def main() -> None:
    app = App()

    environment = app.node.try_get_context("environment") or "test"
    image_tag = app.node.try_get_context("imageTag") or "synth-only"

    build_stacks(app, environment, image_tag)

    if str(app.node.try_get_context("nag")).lower() == "true":
        Validations.of(app).add_plugins(AwsSolutionsChecks(app))

    app.synth()


if __name__ == "__main__":
    main()
