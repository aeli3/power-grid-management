from aws_cdk import Acknowledgment, Validations
from constructs import Construct


def acknowledge(resource: Construct, rule: str, reason: str) -> None:
    Validations.of(resource.node.default_child).acknowledge(
        Acknowledgment(id=f"AwsSolutions::AwsSolutions-{rule}", reason=reason)
    )
