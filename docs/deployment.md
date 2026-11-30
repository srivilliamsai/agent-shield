# Deployment

Deploy the full Agent Shield stack with AWS CDK. Use a dedicated AWS environment for the sample data and accounts.

## Prerequisites

- AWS CLI and AWS CDK v2 CLI with access to your target account and Region.
- Node.js 22 or 24 for CDK, Python 3.12 for the application, and Docker with Linux ARM64 build support.
- Bedrock and AgentCore availability for the configured model, Runtime V2, and Gateway policy features. The example uses `us-east-1`. The company-policy Lambda also selects that Region explicitly.
- A Regional REST API integration timeout quota of at least 90 seconds for this stack. Check API Gateway in AWS Service Quotas before deploying. AWS may adjust the account's Regional throttle quota when approving a longer timeout. [CDK prerequisites](https://docs.aws.amazon.com/cdk/v2/guide/prerequisites.html) · [API Gateway quotas](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-execution-service-limits-table.html)

The company-policy tool also requires a Bedrock Knowledge Base. To use it, supply the ID of an existing Knowledge Base in the policy Lambda's `KB_ID` environment setting in the stack definition before deploying. [Stack configuration](../cdk/stacks/main_stack.py) · [Policy lookup Lambda](../tool-lambdas/company-policy-lookup/lambda_function.py)

## Deploy the stack

Run from the repository root in Bash using the AWS CLI profile for your target environment.

```bash
export AWS_REGION=us-east-1
export AWS_DEFAULT_REGION="$AWS_REGION"
aws sts get-caller-identity

python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r cdk/requirements.txt
./scripts/install-lambda-deps.sh

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
cd cdk
cdk bootstrap "aws://${ACCOUNT_ID}/${AWS_REGION}"
cdk diff ProductionAgentGuardrailsStack
cdk deploy ProductionAgentGuardrailsStack
```

The dependency script vendors packages used by the Lambda assets, including `fpdf2` for the return-label handler. CDK packages the agent in a Linux ARM64 Docker build, verifies the pinned Box release archive, and deploys the Runtime and its trusted entrypoint.

Review `cdk diff` before applying an update. Investigate replacements of user pools, tables, or buckets before proceeding. Some resource names are fixed within an account or Region, so plan a migration if an existing resource conflicts. The sample stack uses destructive removal policies and automatic deletion for its S3 buckets. Retain data and plan references before retiring an environment. [Dependency script](../scripts/install-lambda-deps.sh) · [CDK stack](../cdk/stacks/main_stack.py)

## Seed the sample environment

From the repository root, run the setup script against the new stack. It creates two synthetic Cognito users and seeds three orders with recent purchase dates. Supply a password that meets the user pool's requirements.

```bash
read -r -s -p "Password for the sample users " DEMO_PASSWORD
printf '\n'
DEMO_PASSWORD="$DEMO_PASSWORD" ./scripts/post-deploy-setup.sh
unset DEMO_PASSWORD
```

The account and Region used by the AWS CLI must match the deployment. The script uses `ProductionAgentGuardrailsStack` by default and accepts a `STACK_NAME` override when looking up the user pool. It writes the order fixtures to the `Orders` table. Use a fresh sample environment because the script creates user records and writes rows at fixed sample keys. [Sample setup script](../scripts/post-deploy-setup.sh)

## Connect the frontend

Read the CloudFormation outputs from the deployed stack. Update `CONFIG` in the frontend for your local environment.

| Frontend setting | Stack output |
| --- | --- |
| `cognitoDomain` | `CognitoDomain` with the `https://` prefix removed. |
| `clientId` | `ClientId`. |
| `apiEndpoint` | `ApiEndpoint` with its `/chat` path. |

```bash
python3 frontend/server.py
```

Open [localhost:8080](http://localhost:8080/). Use the exact origin registered in the Cognito app client. The default redirect at this port is `http://localhost:8080/callback`. A hosted frontend requires an HTTPS origin and a corresponding Cognito callback configuration. The CDK app provisions the backend, so host the static files separately for a hosted deployment. [Frontend configuration](../frontend/index.html) · [Local server](../frontend/server.py)

## Confirm the deployment

Use the sample account `john.smith` and the password you supplied. Confirm it can look up order `12345`. Then check that the same account cannot obtain the details of order `67890`. Review the supported return and escalation paths with the checklist in [Operations](operations.md#deployed-smoke-checks).
