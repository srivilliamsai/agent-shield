# Agent Shield

Agent Shield is an AWS reference implementation for an AI customer-support assistant. Customers can look up orders, check warranty and return eligibility, request a shipping label, and open a case for human follow-up. The reference deployment uses synthetic AnyCompany Robotics orders.

This project extends a customer-support reference implementation with a retry-safe return-label handler, a refreshed support frontend, and an AWS Well-Architected Reliability review.

## Supported workflows

| Customer request | What Agent Shield does |
| --- | --- |
| Find an order or check a warranty | Looks up the matching order and returns its details or warranty status. |
| Start a return | Checks the order against the sample return policy and can issue a shipping-label reference for a permitted request. |
| Ask about company policy | Searches the configured Amazon Bedrock Knowledge Base. |
| Get help from a person | Records an escalation case and gives the customer the case ID once the case is created. |

## Architecture

```mermaid
flowchart TD
    Browser["Customer browser"] <-->|"Sign in and receive ID token"| Cognito["Amazon Cognito"]
    Browser -->|"Authenticated POST /chat"| API["API Gateway + AWS WAF"]
    API --> BFF["Backend-for-frontend Lambda"]
    BFF -->|"IAM invocation"| Runtime["AgentCore Runtime V2 · Strands agent in Box"]
    Runtime --> Model["Amazon Bedrock model + Guardrails"]
    Runtime --> Memory["AgentCore Memory"]
    Runtime --> Gateway["AgentCore Gateway · identity and tool policies"]
    Gateway --> Tools["Tool Lambdas"]
    Tools --> Records["DynamoDB · orders and cases"]
    Tools --> Labels["Private S3 · return-label PDFs"]
    Tools --> KB["Bedrock Knowledge Base"]
```

The browser sends a signed-in customer's request to the API. The backend-for-frontend invokes the Runtime with IAM and passes the customer authorization. Each Strands turn runs inside Box. The agent uses Bedrock to generate a reply, Memory to retain conversation context, and Gateway to invoke permitted customer tools. [Architecture details](docs/architecture.md)

### Where controls are enforced

| Boundary | Control |
| --- | --- |
| Browser to API | The Cognito authorizer validates customer tokens. AWS WAF applies managed rules and IP-based rate limiting. |
| Runtime to agent process | Box restricts the worker's filesystem, writes, and network destinations. The trusted host manages the Runtime's credentials. |
| Agent to customer tools | The Gateway applies Cedar and Dogwood policies. A label request below $500 requires a prior eligibility response for the same order in that session. Requests at or above $500 require escalation in the sample workflow. |
| Tool to customer data | The return-label handler checks the authenticated owner and stored order total before conditionally writing the PDF to private S3. |

The system design describes the tool contracts and the distinction between the earlier eligibility response and approval of a return. [System design](docs/system-design.md)

## Run the frontend locally

From the repository root, start the Python development server.

```bash
python3 frontend/server.py
```

Open [localhost:8080](http://localhost:8080/). The public support page is available immediately. Sign-in and chat use the Cognito and API Gateway settings from a deployed stack. [Configure the frontend](docs/deployment.md#connect-the-frontend)

## Deploy on AWS

The AWS CDK stack provisions Cognito, a Regional API Gateway REST API with AWS WAF, AgentCore Runtime V2, AgentCore Gateway and Memory, Bedrock Guardrails, and the supporting Lambda, DynamoDB, and S3 resources. The deployment guide covers prerequisites, packaging, sample data, and a post-deploy check. [Deployment guide](docs/deployment.md)

## Try a sample return

After deploying the stack, seeding the sample data, and configuring the frontend, sign in as `john.smith` with the password you set for the sample account.

1. Ask **“What is the status of order 12345?”** to confirm the agent can find the seeded order.
2. In the same conversation, ask **“Can I return order 12345?”** and then request its shipping label.
3. Repeat the label request and compare the references. A successful repeat reuses the reference for the stored PDF.

The deployed smoke checks also cover access to another customer's order, human escalation, and follow-up messages. [Deployed smoke checks](docs/operations.md#deployed-smoke-checks)

## Run the tests

Use Python 3.12 to match the deployed runtime. The tests simulate AWS calls and exercise the actual return-label PDF generation and the Box launcher configuration.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r agent/requirements.txt -r tool-lambdas/return-label-generator/requirements.txt pytest
python -m pytest -q
```

The tests cover sequential and concurrent label requests, recovery after a lost write response, invalid order requests, and the Box launcher's credential and failure paths. GitHub Actions runs the Python suite on pull requests and pushes to `main`. Run the additional boundary probes and smoke tests against your deployment before relying on these controls with customer data. [CI workflow](.github/workflows/ci.yml) · [Verification and operations](docs/operations.md)

## Reliability results

The Reliability review identified duplicate PDF creation when a client retried a label request. The updated handler derives one key from the verified customer and order, then uses a conditional S3 write. These recorded results come from direct Lambda invocations using fresh synthetic orders and a versioned S3 bucket in an isolated AWS stack in `us-east-1`. [Review scope and results](docs/well-architected-review.md#aws-verification)

| Test | Distinct label references | New S3 PDF versions |
| --- | --- | --- |
| Baseline, 3 sequential requests | 3 | 3 |
| Updated, 3 sequential requests | 1 | 1 |
| Updated, 3 concurrent requests | 1 | 1 |

The updated handler returned `403` for a wrong customer and `400` for a mismatched amount. The two rejected calls created zero PDF versions. The JSON captures contain test counts and status codes. [Baseline evidence](hackathon/evidence/aws-before.json) · [Updated evidence](hackathon/evidence/aws-after.json)

The baseline is the archived handler used for the before-fix AWS run. Agent Shield’s first public commit already contains the retry fix. [Reproduce the isolated AWS check](hackathon/README.md)

## Documentation

| Guide | Covers |
| --- | --- |
| [Architecture](docs/architecture.md) | Components, trust boundaries, and where each control is enforced. |
| [System design](docs/system-design.md) | Chat request flow, tool inputs, data stores, and return-label idempotency. |
| [Deployment](docs/deployment.md) | AWS setup, CDK packaging, configuration, and sample data. |
| [Operations](docs/operations.md) | Local and deployed checks, logs, troubleshooting, and rollout. |
| [Well-Architected Review](docs/well-architected-review.md) | The Reliability review of the return-label workflow, AWS verification results, and remaining work. |

## Repository layout

```text
agent-shield/
├── LICENSE
├── .github/
│   └── workflows/
│       └── ci.yml
├── .gitignore
├── README.md
├── agent/
│   ├── README.md
│   ├── agent.py
│   ├── basic_agent.py
│   ├── box_policy.dw
│   ├── boxed_worker.py
│   ├── requirements.txt
│   ├── runtime_app.py
│   ├── steering.py
│   └── steering_deterministic.py
├── cdk/
│   ├── README.md
│   ├── app.py
│   ├── cdk.json
│   ├── lambdas/
│   │   ├── bff/
│   │   │   ├── handler.py
│   │   │   └── requirements.txt
│   │   ├── gateway_custom_resource/
│   │   │   ├── handler.py
│   │   │   ├── policy_attach.py
│   │   │   └── requirements.txt
│   │   ├── gateway_interceptor/
│   │   │   └── handler.py
│   │   └── policy_engine_attach/
│   │       └── handler.py
│   ├── requirements.txt
│   ├── scripts/
│   │   └── create_zip.py
│   └── stacks/
│       ├── __init__.py
│       └── main_stack.py
├── docs/
│   ├── architecture.md
│   ├── deployment.md
│   ├── operations.md
│   ├── system-design.md
│   └── well-architected-review.md
├── frontend/
│   ├── assets/
│   │   └── shield-chat.webp
│   ├── index.html
│   ├── server.py
│   └── styles.css
├── hackathon/
│   ├── README.md
│   ├── constraints.txt
│   ├── evidence/
│   │   ├── aws-after.json
│   │   └── aws-before.json
│   ├── package.sh
│   ├── revisions.tsv
│   ├── template.yaml
│   └── verify.py
├── scripts/
│   ├── README.md
│   ├── install-lambda-deps.sh
│   ├── post-deploy-setup.sh
│   └── test-box-boundaries.py
├── tests/
│   ├── README.md
│   ├── test_box_runtime.py
│   └── test_return_labels.py
└── tool-lambdas/
    ├── README.md
    ├── check-return-eligibility/
    │   └── lambda_function.py
    ├── company-policy-lookup/
    │   └── lambda_function.py
    ├── create-case/
    │   └── lambda_function.py
    ├── issue-refund/
    │   ├── lambda_function.py
    │   └── requirements.txt
    ├── order-lookup/
    │   └── lambda_function.py
    ├── return-label-generator/
    │   ├── lambda_function.py
    │   └── requirements.txt
    └── warranty-lookup/
        └── lambda_function.py
```

## License

Agent Shield’s original contributions are available under the MIT License. Inherited material and third-party dependencies remain subject to their applicable terms. [MIT license](LICENSE)
