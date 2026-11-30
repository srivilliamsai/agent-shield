# Architecture

Agent Shield separates customer authentication, agent execution, tool authorization, and data access. Each layer has its own inputs and permissions.

## Components and request path

```mermaid
flowchart LR
    Browser["Customer browser"] <-->|"OAuth authorization code"| Cognito["Amazon Cognito"]
    Browser -->|"POST /chat with ID token"| API["Regional REST API with AWS WAF"]
    Cognito -.->|"User pool authorizer"| API
    API --> BFF["Backend-for-frontend Lambda"]
    BFF -->|"IAM invocation"| Host
    subgraph Runtime["AgentCore Runtime V2 session"]
        Host["Trusted HTTP entrypoint"] --> Worker["Strands worker inside Box"]
        Worker --> Egress["Trusted Box egress proxy"]
    end
    Egress --> Model["Bedrock model and Guardrails"]
    Egress --> Memory["AgentCore Memory"]
    Egress --> Gateway["AgentCore Gateway"]
    Gateway --> Policy["Cedar and Dogwood policy engine"]
    Gateway --> Interceptor["Customer identity interceptor"]
    Gateway --> Tools["Tool Lambdas"]
    Tools --> Dynamo["DynamoDB orders and cases"]
    Tools --> S3["Private S3 return labels"]
    Tools --> KB["Bedrock Knowledge Base"]
```

| Component | Responsibility | Source |
| --- | --- | --- |
| Browser and edge | Cognito sign-in, REST authorization, WAF managed rules, and an IP-based rate rule. | [Frontend](../frontend/index.html) · [CDK stack](../cdk/stacks/main_stack.py) |
| Backend-for-frontend | Passes the prompt and original customer authorization to the Runtime and invokes it with IAM. | [BFF handler](../cdk/lambdas/bff/handler.py) |
| Runtime host | Loads configuration from SSM, prepares a private Box environment, and starts one contained worker for an invocation. | [Runtime entrypoint](../agent/runtime_app.py) |
| Box worker | Runs the Strands agent, loads Gateway tools, and uses the configured model, memory, and Gateway routes through Box. | [Worker](../agent/boxed_worker.py) · [Egress policy](../agent/box_policy.dw) |
| AgentCore Gateway | Authenticates Cognito-issued tokens, exposes six MCP tools, and enforces tool policies. The interceptor supplies the customer identifier from the token claims. | [Gateway and policies](../cdk/stacks/main_stack.py) · [Interceptor](../cdk/lambdas/gateway_interceptor/handler.py) |
| Customer tools | Read order and warranty data, check return eligibility, retrieve company policy, write return labels, and record support cases. | [Tool handlers](../tool-lambdas/) |

## Runtime isolation

AgentCore Runtime provides the session microVM. Box confines the Strands process inside that environment. The trusted launcher prepares a read-only application grant, a writable workspace for the turn, and private operator files outside the worker's filesystem grants. The launcher resolves the runtime role's temporary AWS credentials and holds the original customer token outside the worker. Box substitutes credentials for allowed AWS and Gateway requests through its egress proxy.

The allowlist covers the configured Bedrock Converse routes, the configured AgentCore Memory resource, and the customer Gateway's HTTPS `/mcp` route. The Gateway connection is mediated as HTTP, so per-tool business rules are evaluated at AgentCore Gateway. The launcher cleans up the turn workspace after the worker exits. A Box startup failure or deadline produces a controlled retry message and stops the contained turn. [Box launcher](../agent/runtime_app.py) · [Box policy](../agent/box_policy.dw)

Bedrock Guardrails apply content and topic controls to configured model calls. The application's model-based steering handler reviews the reply for issues such as unconfirmed outcomes and unsupported contact details. Those are application controls. Box governs filesystem and network access, and the Gateway and tool handlers govern what a request can do with customer data. [Agent configuration](../agent/agent.py) · [Response steering](../agent/steering.py)

## Tool authorization

- **Account identity.** Cognito provisions an immutable `custom:customer_id` attribute. AgentCore Gateway validates the caller against the configured issuer and audience. The request interceptor uses that claim to populate the customer field on tool calls.
- **Tool permission.** The Gateway uses an enforced policy engine. Cedar permits the read and case tools for authenticated principals. A separate Cedar rule forbids return-label requests at or above $500.
- **Return sequencing.** The Dogwood rule permits a label below $500 after a matching eligibility-tool response for the same order within an hour in the same policy session. The predicate matches the event and order input. The returned eligibility decision belongs to the business workflow.
- **Resource validation.** The label handler requires an authenticated customer and compares that identity and the requested amount with the stored order. Restrict direct Lambda invocation with IAM because administrative invocation can bypass the Gateway rules.

Details on the request schema, eligibility behavior, and return-label writes are in the [system design](system-design.md). [AgentCore services](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html)
