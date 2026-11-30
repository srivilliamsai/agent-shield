# Project scripts

Run these commands from the repository root. The AWS setup script uses the active AWS CLI account and Region.

| Script | Purpose |
| --- | --- |
| [`install-lambda-deps.sh`](install-lambda-deps.sh) | Prepares dependencies in the Lambda asset directories for the CDK build. |
| [`post-deploy-setup.sh`](post-deploy-setup.sh) | Sets up the synthetic Cognito accounts and order fixtures after deployment. Follow the [sample setup instructions](../docs/deployment.md#seed-the-sample-environment). |
| [`test-box-boundaries.py`](test-box-boundaries.py) | Probes process isolation on Linux ARM64 against an extracted AgentCore Runtime bundle. See the [boundary test prerequisites](../docs/operations.md#local-checks). |
