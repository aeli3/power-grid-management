# AWS infrastructure

The [Python CDK app](infra/app.py) defines three stacks per environment (`test`, `prod`) in `eu-central-1`. All stacks run the same container image as local Docker Compose.

```mermaid
flowchart TD
    Client[Authenticated client] --> Gateway[API Gateway HTTP API / IAM]
    Gateway --> Link[VPC Link]
    Link --> API[Private ECS Fargate service]
    Map[Cloud Map] -.-> Link
    API --> DB[(RDS PostgreSQL)]
    Ops[ECS operations task] --> DB
    S3[Private S3 seed bucket] --> Ops
```

## Layout

```text
infra/
├── app.py              # Builds the three stacks for the selected environment
├── settings.py         # Per-environment sizing and retention
├── stacks/
│   ├── foundation.py   # VPC, RDS PostgreSQL, ECR, ECS cluster, S3 seed bucket
│   ├── operations.py   # One-off task: migrations, grid_app login, seed import
│   ├── application.py  # Fargate service, Cloud Map, VPC Link, IAM-protected HTTP API
│   ├── tasks.py        # Shared Fargate task and container definitions
│   └── security.py     # Helper to record scoped cdk-nag exceptions
├── scripts/deploy.py   # Ordered deployment: stacks, image push, migration gate
└── tests/              # CDK assertions, security controls, deployment script
```

## Stacks

Stacks deploy in this order. Later stacks reference resources from the foundation.

| Stack | Contents |
| --- | --- |
| `PowerGrid-<env>-Foundation` | Two-AZ VPC, encrypted RDS PostgreSQL in isolated subnets, ECR repository, ECS cluster, private S3 seed bucket. |
| `PowerGrid-<env>-Operations` | Task definition that runs [`scripts/migrate.py`](scripts/migrate.py) (Alembic and the restricted `grid_app` database login). The same task can run [`scripts/import_s3.py`](scripts/import_s3.py), which reads only `seed/sources.json` and `seed/consumers.json`. |
| `PowerGrid-<env>-Application` | Private Fargate service with deployment rollback, discovered through Cloud Map and exposed by an IAM-authenticated API Gateway HTTP API through a VPC Link. |

Credentials come from Secrets Manager: the operations task uses the admin login, and the API uses `grid_app`. Flow, API access and container logs go to CloudWatch with seven-day retention.

## Environments

Values come from [`infra/settings.py`](infra/settings.py).

| Setting | Test | Production |
| --- | --- | --- |
| API tasks | 1 | 2 |
| Task size | 0.25 vCPU / 512 MiB | 0.5 vCPU / 1 GiB |
| NAT gateways | 1 | 2 |
| RDS | Single-AZ, removed with the stack | Multi-AZ, deletion protection, retained |
| Backup retention | 1 day | 7 days |
| VPC flow logs | Rejected traffic | All traffic |
| Container Insights | Disabled | Enabled |

## Checks

[Infrastructure CI](.github/workflows/infra.yml) runs the infrastructure tests, synthesises both environments with cdk-nag and checks the templates with cfn-lint. Scoped cdk-nag exceptions are recorded next to their resource with `acknowledge()`.

Requires Node.js 22 and pnpm 11.15.0 in addition to uv. From the repository root:

```sh
uv run --locked --all-packages pytest infra/tests
cd infra
pnpm install --frozen-lockfile --ignore-scripts
pnpm exec cdk synth --no-lookups -c nag=true -c environment=test --output cdk.out/test
uv run --locked cfn-lint -r eu-central-1 -t cdk.out/test/*.template.json
```

Repeat the last two commands with `prod` in place of `test`.

## Deployment (optional)

Deployment creates billable resources and applies CDK changes without prompting. Select an AWS profile with deployment access, then from the repository root:

```sh
uv sync --locked --all-packages
cd infra
pnpm install --frozen-lockfile --ignore-scripts
pnpm exec cdk bootstrap aws://ACCOUNT_ID/eu-central-1   # once per account and region
cd ..
uv run --locked --all-packages python infra/scripts/deploy.py test
```

[`deploy.py`](infra/scripts/deploy.py) synthesises and lints the templates, builds the image, deploys Foundation, pushes the image to ECR, deploys Operations, runs the migration task and continues to Application only if it exits with code zero. It generates a unique image tag unless one is passed after the environment. The [deployment workflow](.github/workflows/deploy.yml) uses the same script and is disabled; enabling it requires GitHub environments with OIDC trust and an `AWS_DEPLOY_ROLE_ARN` variable.

To tear down the test environment, empty the seed bucket if you uploaded files, then:

```sh
cd infra
pnpm exec cdk destroy -c environment=test PowerGrid-test-Application PowerGrid-test-Operations PowerGrid-test-Foundation
```
