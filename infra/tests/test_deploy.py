from unittest.mock import Mock, patch

import pytest

from scripts import deploy


@pytest.mark.parametrize("exit_code", [0, 1, None])
def test_rollout_requires_successful_migration(monkeypatch, exit_code):
    monkeypatch.setattr("sys.argv", ["deploy.py", "test", "example"])
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    ecs = Mock()
    ecs.run_task.return_value = {"tasks": [{"taskArn": "migration"}]}
    ecs.describe_tasks.return_value = {
        "tasks": [{"containers": [{"name": "app", "exitCode": exit_code}]}]
    }
    sts = Mock()
    sts.get_caller_identity.return_value = {"Account": "123456789012"}
    stacks = Mock(
        side_effect=[
            {
                "RepositoryUri": "example",
                "ClusterName": "cluster",
                "ApplicationSubnetIds": "a,b",
                "OperationsSecurityGroupId": "sg",
            },
            {"OperationsTaskDefinition": "definition"},
            {"ApiEndpoint": "https://example.com"},
        ]
    )

    with (
        patch.object(deploy.boto3, "client", side_effect={"sts": sts, "ecs": ecs}.__getitem__),
        patch.object(deploy, "validate"),
        patch.object(deploy, "run"),
        patch.object(deploy, "push_image"),
        patch.object(deploy, "deploy_stack", stacks),
    ):
        if exit_code == 0:
            deploy.main()
        else:
            with pytest.raises(SystemExit, match="Migration failed"):
                deploy.main()

    ecs.get_waiter.assert_called_once_with("tasks_stopped")
    ecs.get_waiter.return_value.wait.assert_called_once_with(cluster="cluster", tasks=["migration"])
    expected = ["PowerGrid-test-Foundation", "PowerGrid-test-Operations"]
    if exit_code == 0:
        expected.append("PowerGrid-test-Application")
    assert [call.args[0] for call in stacks.call_args_list] == expected
