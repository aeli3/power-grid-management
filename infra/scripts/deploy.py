"""Deploy the foundation, migrate the database, then roll out the API."""

import argparse
import base64
import os
import re
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import boto3

INFRA = Path(__file__).resolve().parents[1]
ROOT = INFRA.parent
REGION = "eu-central-1"


def run(*args: str, stdin: str | None = None) -> None:
    # Resolve pnpm.cmd on Windows as well as native executables on Linux.
    executable = shutil.which(args[0])
    if not executable:
        raise SystemExit(f"Missing command: {args[0]}")
    subprocess.run([executable, *args[1:]], cwd=INFRA, input=stdin, text=True, check=True)


def validate(stage: str, tag: str, assembly: Path) -> None:
    run(
        "pnpm",
        "exec",
        "cdk",
        "synth",
        "--no-lookups",
        "-c",
        "nag=true",
        "-c",
        f"environment={stage}",
        "-c",
        f"imageTag={tag}",
        "--output",
        str(assembly),
    )
    templates = sorted(assembly.glob("*.template.json"))
    if not templates:
        raise SystemExit("CDK produced no templates")
    run("cfn-lint", "-r", REGION, "-t", *map(str, templates))


def deploy_stack(name: str, assembly: Path) -> dict[str, str]:
    print(f"Deploying {name}", flush=True)
    run(
        "pnpm",
        "exec",
        "cdk",
        "deploy",
        name,
        "--app",
        str(assembly),
        "--exclusively",
        "--require-approval",
        "never",
    )
    stack = boto3.client("cloudformation").describe_stacks(StackName=name)["Stacks"][0]
    return {entry["OutputKey"]: entry["OutputValue"] for entry in stack["Outputs"]}


def push_image(repository: str, tag: str) -> None:
    auth = boto3.client("ecr").get_authorization_token()["authorizationData"][0]
    username, password = base64.b64decode(auth["authorizationToken"]).decode().split(":", 1)
    registry = repository.split("/")[0]
    run("docker", "login", "--username", username, "--password-stdin", registry, stdin=password)
    run("docker", "tag", f"power-grid:{tag}", f"{repository}:{tag}")
    run("docker", "push", f"{repository}:{tag}")


def migrate(foundation: dict[str, str], definition: str) -> None:
    ecs = boto3.client("ecs")
    cluster = foundation["ClusterName"]
    result = ecs.run_task(
        cluster=cluster,
        taskDefinition=definition,
        launchType="FARGATE",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": foundation["ApplicationSubnetIds"].split(","),
                "securityGroups": [foundation["OperationsSecurityGroupId"]],
                "assignPublicIp": "DISABLED",
            }
        },
    )
    if result.get("failures") or not result.get("tasks"):
        raise SystemExit(f"Could not start migrations: {result.get('failures')}")

    arn = result["tasks"][0]["taskArn"]
    print(f"Waiting for migrations in {arn}", flush=True)
    ecs.get_waiter("tasks_stopped").wait(cluster=cluster, tasks=[arn])
    status = ecs.describe_tasks(cluster=cluster, tasks=[arn])
    if not status.get("tasks"):
        raise SystemExit(f"Could not verify migrations: {status.get('failures')}")
    task = status["tasks"][0]
    for container in task["containers"]:
        if container["name"] == "app" and container.get("exitCode") == 0:
            return
    raise SystemExit(f"Migration failed. Check logs for {arn}. {task.get('stoppedReason', '')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("environment", choices=["test", "prod"])
    parser.add_argument("tag", nargs="?", default=uuid4().hex, help="Unique ECR image tag")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}", args.tag):
        parser.error("Invalid image tag")

    os.environ["AWS_REGION"] = os.environ["AWS_DEFAULT_REGION"] = REGION
    account = boto3.client("sts").get_caller_identity()["Account"]
    prefix = f"PowerGrid-{args.environment}"
    assembly = INFRA / "cdk.out" / args.environment
    print(f"Deploying {prefix} image {args.tag} to {account} in {REGION}", flush=True)

    validate(args.environment, args.tag, assembly)
    run("docker", "build", "--platform", "linux/amd64", "-t", f"power-grid:{args.tag}", str(ROOT))
    foundation = deploy_stack(f"{prefix}-Foundation", assembly)
    push_image(foundation["RepositoryUri"], args.tag)
    operations = deploy_stack(f"{prefix}-Operations", assembly)
    migrate(foundation, operations["OperationsTaskDefinition"])
    application = deploy_stack(f"{prefix}-Application", assembly)
    print(f"API endpoint: {application['ApiEndpoint']}")


if __name__ == "__main__":
    main()
