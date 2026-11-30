# System design

## Chat request

1. The browser signs the customer in through Cognito's authorization-code flow. The frontend exchanges the callback code and stores the ID token and a generated session ID in browser `sessionStorage`.
2. The browser sends JSON to the configured `POST /chat` endpoint. API Gateway authenticates the request with the Cognito user pool authorizer. The BFF invokes AgentCore Runtime synchronously using IAM and passes the validated customer authorization and runtime session ID.
3. The trusted Runtime host checks that the request has a prompt, an authenticated subject, and a session. It loads the deployment configuration and starts one Box worker. The worker uses the customer subject and runtime session to retrieve conversation state and forwards the session ID as the Gateway policy session ID.
4. The agent invokes any allowed tools, produces a response, and the browser displays the returned text. The BFF returns JSON after the Runtime reply is available. A contained turn failure can arrive as a retry message in a successful HTTP response, so operational checks should also inspect business outcomes.

| Interface | Contract |
| --- | --- |
| Chat body | JSON object with a `prompt` string. The BFF also accepts `message`. |
| Customer authentication | `Authorization: Bearer <Cognito ID token>`. |
| Runtime session | `X-Amzn-Bedrock-AgentCore-Runtime-Session-Id`. The browser sends the current session ID with every turn. |
| Chat reply | JSON object with a `response` string for a normal reply. Edge, authorization, and integration failures can return HTTP errors. |
| Gateway session | The worker sends `x-amzn-bedrock-agentcore-policy-session-id` on MCP requests. Sign out of the frontend and sign in again to create a new browser session. |

The frontend, BFF, and worker implement these contracts. [Frontend](../frontend/index.html) · [BFF handler](../cdk/lambdas/bff/handler.py) · [Box worker](../agent/boxed_worker.py)

## Customer tools

| Gateway target | Inputs from the caller | Effect |
| --- | --- | --- |
| `order-lookup-tool` | `orderId` | Reads the matching order record. |
| `warranty-lookup-tool` | `orderId` | Reads the order's warranty information. |
| `check-return-eligibility-tool` | `order_id` | Evaluates purchase date, the configured 30-day window, and whether the order is marked returned. |
| `company-policy-lookup` | `query` | Retrieves information from the configured Bedrock Knowledge Base. |
| `return-label-generator` | `orderId`, numeric `amount` | Verifies customer and amount, then stores a label PDF in S3. |
| `create-case-tool` | `reason` | Writes an open case associated with the authenticated customer. |

The Gateway supplies `_authenticated_customer_id` for customer-scoped tools when the token contains the claim. The label handler and case handler require it. The order, warranty, and eligibility lookups compare ownership when customer and order ownership fields are available. Provision both fields for sample data and validate missing-claim and missing-owner handling before using customer records. [Gateway schemas](../cdk/stacks/main_stack.py) · [Tool handlers](../tool-lambdas/)

## Return-label workflow

```mermaid
sequenceDiagram
    participant A as Support agent
    participant G as AgentCore Gateway
    participant E as Eligibility Lambda
    participant L as Return-label Lambda
    participant O as DynamoDB Orders
    participant S as Private S3 bucket

    A->>G: Request eligibility for this order
    G->>E: Invoke eligibility tool
    E->>O: Read order and purchase date
    E-->>G: Return eligibility result
    G-->>A: Return result and record tool response
    A->>G: Request label for the same order and total
    G->>G: Check amount and matching response in this session
    G->>L: Invoke permitted label request
    L->>O: Read stored owner and amount
    L->>S: Put PDF if the stable key is absent
    S-->>L: Store PDF or report key already exists
    L-->>A: Return the stable label reference through Gateway
```

The agent checks eligibility before requesting a label. The Gateway requires the earlier response event for the same order within one hour and an amount below $500. Requests at or above $500 are routed to a human escalation in the application workflow. The Gateway predicate checks the response event and its order input. A production label flow should revalidate eligibility at the write boundary or require an authoritative approval record. [Gateway policies](../cdk/stacks/main_stack.py) · [Agent workflow](../agent/agent.py)

The label handler verifies that the authenticated customer owns the DynamoDB order and that the amount matches the stored total. It normalizes the numeric order ID and derives a stable key from the verified owner and order. Then it renders the PDF and uses S3 `If-None-Match: *` to create the object only when the current key is absent. It treats an existing-object response as success and makes one additional conditional attempt for a write conflict. Repeated valid requests reuse the reference while the object exists. [Label handler](../tool-lambdas/return-label-generator/lambda_function.py) · [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)

| Handler result | Meaning |
| --- | --- |
| 200 | The PDF is stored or the expected object already exists. |
| 400 | A required field is missing, the order ID or amount is invalid, or the amount differs from the stored total. |
| 403 | Customer identity is missing or does not match the stored owner. |
| 404 | The order is absent or the current handler could not read it. Separating dependency failures from missing records remains open. |
| 500 | The handler encountered an unexpected or storage error. |

The table describes tool-level statuses. Chat clients receive the agent's response through the BFF. The label URL represents the synthetic example. An authenticated label download service and refund settlement are separate integrations that the reference workflow would need for customer use.

## Data and state

| Data | Store | Lifecycle |
| --- | --- | --- |
| Order details and ownership | DynamoDB `Orders`, keyed by numeric `orderId` | The sample setup script seeds recent orders for two synthetic customers. |
| Return PDFs | Private versioned S3 bucket | The current stack applies a 30-day expiration rule. Define noncurrent-version retention and recovery requirements before persistent use. |
| Cases | DynamoDB `Cases`, keyed by generated `case_id` | Stores customer ID, reason, status, and creation time. |
| Conversation | AgentCore Memory, scoped by actor and session | The stack configures 90-day expiration. Box state is created and cleaned up per turn. |
| Tool authorization history | AgentCore Gateway policy session | The eligibility rule observes matching tool responses in the active policy session. |

The stack also provisions a `Refunds` table and a transcripts bucket. The active Gateway routes and chat path use the tool and state stores described above. [CDK resources](../cdk/stacks/main_stack.py)

For evidence on duplicate writes and the remaining reliability work, see the [Well-Architected Review](well-architected-review.md).
