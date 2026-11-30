# Customer tools

The [CDK stack](../cdk/stacks/main_stack.py) registers six customer tools with AgentCore Gateway. The [system design](../docs/system-design.md#customer-tools) lists their inputs and effects.

| Workflow | Handlers |
| --- | --- |
| Orders and warranty | [Order lookup](order-lookup/lambda_function.py) and [warranty lookup](warranty-lookup/lambda_function.py) read order records. |
| Returns | [Eligibility](check-return-eligibility/lambda_function.py) evaluates the return window. [Label generation](return-label-generator/lambda_function.py) verifies ownership and amount before conditionally writing a PDF to private S3. |
| Policy and escalation | [Policy lookup](company-policy-lookup/lambda_function.py) queries the configured Knowledge Base. [Case creation](create-case/lambda_function.py) records an escalation in DynamoDB. |

The [return-label workflow](../docs/system-design.md#return-label-workflow) explains the retry behavior and its verification.
