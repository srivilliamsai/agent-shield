# AWS infrastructure

The [CDK entrypoint](app.py) registers `ProductionAgentGuardrailsStack`. The [stack definition](stacks/main_stack.py) provisions authentication, the chat API, AgentCore Runtime and Gateway, customer tools, and data stores.

The [backend-for-frontend](lambdas/bff/handler.py) invokes the Runtime with IAM and forwards customer authorization. The [Gateway interceptor](lambdas/gateway_interceptor/handler.py) supplies the customer claim to the tool call.

Use the [deployment guide](../docs/deployment.md#deploy-the-stack) to prepare dependencies, review the CDK diff, and deploy to your AWS account. The [architecture guide](../docs/architecture.md#components-and-request-path) traces the deployed request path.
