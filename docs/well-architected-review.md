# AWS Well-Architected Review

## Executive summary

The November 30, 2026 Reliability review of the Agent Shield return-label workflow recorded one High, four Medium, and one Low finding. The High finding concerned duplicate shipping labels when a client retried the same request. The updated Lambda uses a stable reference and a conditional S3 write. The later AWS verification demonstrated stable references and one stored PDF in both sequential and concurrent retry tests.

The remaining work covers dependency failures, deployment checks, recovery of issued labels, outcome monitoring, and capacity. This report records the full Reliability assessment for the reviewed workflow. [System design](system-design.md#return-label-workflow) · [Operations guide](operations.md)

## Scope and evidence

| Item | Review basis |
| --- | --- |
| Workload | The return-label Lambda, the DynamoDB order lookup, the private versioned S3 label bucket, and the handler's interface to the broader application. |
| Review mode | AWS Well-Architected Framework Reliability pillar, using the Agent Toolkit for AWS. The full AgentCore chat system and other pillars require separate assessments. |
| Baseline evidence | The archived pre-fix handler, the isolated infrastructure template, and synthetic verification. |
| Coverage | 63 of 63 practices across all 13 Reliability capabilities. The review retrieved each AWS practice page and rechecked ten sampled sources. All ten spot checks passed. |
| Live evidence | Baseline and updated packages invoked in an isolated stack in `us-east-1` using synthetic orders. The verifier recorded results and S3 object versions. |

The baseline review and the later AWS verification answer different questions. The capability scores and practice statuses describe the source and infrastructure before the retry fix. The live results show what the fix changed for the tested requests. [AWS Reliability pillar](https://docs.aws.amazon.com/wellarchitected/latest/framework/reliability.html)

## Reviewed architecture

```mermaid
flowchart LR
    Caller["Authorized test caller"] -->|"IAM invocation"| Label["Return-label Lambda"]
    Label -->|"Read and validate order"| Orders["DynamoDB orders"]
    Label -->|"Store validated PDF"| PDFs["Private versioned S3 bucket"]
    Label -->|"Return reference and result"| Caller
```

The isolated AWS stack uses a Python 3.12 Lambda with a 15-second deadline, an on-demand DynamoDB table, and a versioned S3 bucket with public access blocked. The function's role allows an order read and label writes to the bucket's return-label prefix. The isolated bucket applies 30-day rules to current and noncurrent label versions.

In the broader application, AgentCore Gateway supplies the customer identity and applies tool policy before invocation. The reviewed AWS test invoked the Lambda directly with IAM and supplied synthetic identity and order values. [Application architecture](architecture.md) · [Label handler](../tool-lambdas/return-label-generator/lambda_function.py)

## Baseline scorecard

The scoped Reliability assessment rated the baseline **2 out of 5**. The managed service boundaries and small, independently packaged handler were strengths. Replay behavior and missing business outcome alarms drove the main concerns.

| Baseline practice status | Count |
| --- | ---: |
| Implemented | 3 |
| Partially Implemented | 29 |
| Not Implemented | 6 |
| Not Applicable | 14 |
| Cannot Determine | 11 |
| Total | 63 |

| Capability | Practices | Baseline status | Highest assessed risk |
| --- | ---: | --- | --- |
| REL01 · Manage quotas and constraints | 6 | Partially Implemented | Low |
| REL02 · Plan network topology | 2 | Not Applicable | — |
| REL03 · Design service architecture | 3 | Partially Implemented | Medium |
| REL04 · Prevent distributed failures | 4 | Partially Implemented | Medium |
| REL05 · Mitigate distributed failures | 7 | Partially Implemented | High |
| REL06 · Monitor workload resources | 7 | Partially Implemented | Medium |
| REL07 · Adapt to demand | 4 | Partially Implemented | Medium |
| REL08 · Implement change | 5 | Partially Implemented | Medium |
| REL09 · Back up data | 5 | Partially Implemented | Medium |
| REL10 · Isolate faults | 3 | Implemented | — |
| REL11 · Withstand component failure | 7 | Partially Implemented | Medium |
| REL12 · Test reliability | 5 | Partially Implemented | Low |
| REL13 · Plan for disaster recovery | 5 | Partially Implemented | Low |

## Implemented finding

**F1 · High · Duplicate labels on retry · Verified on AWS.** The baseline generated a new random reference on every valid invocation. If a caller retried after losing a response, the handler could create another PDF and return a different reference. The review linked this finding to idempotent mutations and controlled retries. [REL04-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel04-bp04.html) · [REL05-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp03.html)

The updated handler verifies the stored owner and amount, normalizes the order ID, and derives the same reference from the verified owner and order. It sends S3 a conditional `PutObject` with `If-None-Match: *`. A 412 response means a current object already exists at that key, so the handler reuses its reference. A 409 conflict gets one additional conditional attempt. [Label handler](../tool-lambdas/return-label-generator/lambda_function.py) · [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)

## AWS verification

The baseline and updated packages were deployed to the same isolated stack in `us-east-1`. Each group of valid calls used a fresh synthetic order. The verifier counted the unique returned references and new PDF object versions. [Recorded baseline](../hackathon/evidence/aws-before.json) · [Recorded improvement](../hackathon/evidence/aws-after.json)

| Build | Requests | Distinct references | New S3 PDF versions |
| --- | --- | ---: | ---: |
| Baseline | 3 identical sequential requests | 3 | 3 |
| Updated | 3 identical sequential requests | 1 | 1 |
| Updated | 3 identical concurrent requests | 1 | 1 |

The updated handler returned 403 for the wrong customer and 400 for a mismatched amount. Those two requests together created zero PDF versions. These are Lambda tool results. The live test counts establish retry correctness for the tested workload. Representative throughput and latency measurements are tracked under F6.

Local verification rendered real PDFs with simulated DynamoDB and S3 calls. The repository tests also cover equivalent order IDs, lost write responses, write conflicts, and failed storage requests. [Return-label tests](../tests/test_return_labels.py) · [Test setup](../README.md#run-the-tests)

## Remaining reliability work

| Finding | Risk | Status | Priority and acceptance evidence |
| --- | --- | --- | --- |
| F2 · Distinguish dependency failure from an absent order | Medium | Open | Address in the next handler change. A simulated DynamoDB failure must return a documented retryable result within measured client timeout and retry budgets. [REL05-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp05.html) |
| F3 · Automate deployment verification and rollback | Medium | Open | Add a release check for an identified artifact and dependency failure. A failing check blocks promotion, and an operator can restore the previous build with a tested procedure. [REL08-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp03.html) |
| F4 · Recover issued label references | Medium | Partial | Deriving the key is now deterministic. Set retention and recovery targets and demonstrate recovery of the required PDF version, including references issued by the baseline. [REL09-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp01.html) |
| F5 · Measure and alert on business failures | Medium | Open | Before operating the workload persistently, record creation, reuse, and failure outcomes. Show that a synthetic failure triggers the configured notification. [REL06-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp03.html) |
| F6 · Establish peak capacity and headroom | Low | Open | Set a traffic target and measure latency, throughput, and throttling under a representative load. [REL12-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp03.html) |

## Reliability trade-offs

- A replay still renders a PDF before attempting the conditional write. Measure render time and dependence on S3 before adding a separate lookup or deduplication store.
- Versioning supports recovery while objects are retained. A persistent workload needs retention and restore targets that account for issued references, storage cost, and deletion requirements.

## Full baseline practice assessment

The statuses and risk levels below come from the original scope. The later implementation and live test results for F1 are recorded above.

<details>
<summary>View all 63 Reliability practices</summary>

| AWS practice | Baseline status | Risk | Evidence or gap |
| --- | --- | --- | --- |
| [REL01-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel01-bp01.html) | Cannot Determine | — | The stack identifies three managed services. Account quota limits and an inventory were outside the available evidence. |
| [REL01-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel01-bp02.html) | Not Applicable | — | The isolated deployment uses one Region and one account. |
| [REL01-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel01-bp03.html) | Partially Implemented | Low | The function had a 15-second deadline and bounded per-order work. Sample requests left fixed service constraints untested. |
| [REL01-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel01-bp04.html) | Cannot Determine | — | The review lacked Regional quota usage, utilization history, and alert-response evidence. |
| [REL01-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel01-bp05.html) | Cannot Determine | — | Account quota monitoring and increase-request tracking were outside the available evidence. |
| [REL01-BP06](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel01-bp06.html) | Not Applicable | — | The deployment uses managed services within one Region and has no separate failover footprint. |
| [REL02-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel02-bp01.html) | Not Applicable | — | Direct Lambda invocation uses IAM. The reviewed bucket blocks public access. |
| [REL02-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel02-bp02.html) | Not Applicable | — | The isolated stack uses Regional managed services and does not connect to a hybrid network. |
| [REL03-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel03-bp01.html) | Implemented | — | A dedicated Lambda and two managed stores isolate the return-label operation from the broader agent. |
| [REL03-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel03-bp02.html) | Implemented | — | Validation and PDF issuance live in an independently packaged function. |
| [REL03-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel03-bp03.html) | Partially Implemented | Medium | The Gateway declares typed inputs and the verifier reads a JSON result. The baseline error body could expose dependency details. |
| [REL04-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel04-bp01.html) | Partially Implemented | Medium | DynamoDB and S3 are both synchronous dependencies. The Lambda deadline bounded the invocation, and SDK calls used defaults. |
| [REL04-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel04-bp02.html) | Partially Implemented | Low | Each valid response waits for both the order lookup and the S3 write through managed service APIs. |
| [REL04-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel04-bp03.html) | Not Applicable | — | Each request performs bounded work on one order. A fleet-wide control loop is outside the reviewed workflow. |
| [REL04-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel04-bp04.html) | Not Implemented | Medium | The baseline chose a new random key on every valid call. Three identical local requests created three PDFs. |
| [REL05-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp01.html) | Partially Implemented | Medium | The handler waited for S3 before reporting success. DynamoDB read failures and absent orders shared one result. |
| [REL05-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp02.html) | Partially Implemented | Low | The stack used on-demand Lambda scaling and account-level throttling without a dedicated function concurrency limit. |
| [REL05-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp03.html) | Partially Implemented | High | The baseline used default SDK retries. Replaying a successful request produced an extra PDF. |
| [REL05-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp04.html) | Partially Implemented | Medium | Missing input was rejected early. The function deadline provided the only explicit timeout budget. |
| [REL05-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp05.html) | Partially Implemented | Medium | The Lambda execution limit was explicit. DynamoDB and S3 clients relied on default timeout settings. |
| [REL05-BP06](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp06.html) | Partially Implemented | Low | Durable order data stayed in DynamoDB. The baseline temporarily staged a PDF on the worker filesystem. |
| [REL05-BP07](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp07.html) | Not Applicable | — | One narrow operation requires both the order read and PDF write. Separate traffic or feature tiers were outside scope. |
| [REL06-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp01.html) | Partially Implemented | Medium | Managed services supplied infrastructure metrics. The function had no metric for created or reused labels. |
| [REL06-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp02.html) | Partially Implemented | Low | Standard Lambda logging was available. Structured label outcome records were missing. |
| [REL06-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp03.html) | Not Implemented | Medium | The isolated template configured neither an outcome alarm nor a notification route. |
| [REL06-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp04.html) | Not Applicable | — | The synthetic workload had no declared customer-facing uptime target. |
| [REL06-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp05.html) | Cannot Determine | — | Historical log analysis and account-side retention configuration were outside the available evidence. |
| [REL06-BP06](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp06.html) | Partially Implemented | Low | The verifier checked references and new S3 versions on demand. Continuous business metrics were missing. |
| [REL06-BP07](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp07.html) | Not Implemented | Low | The baseline had no trace instrumentation connecting DynamoDB and S3 calls to a label request. |
| [REL07-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel07-bp01.html) | Partially Implemented | Low | Managed infrastructure scaled on demand. Packaging and deployment were operator-driven. |
| [REL07-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel07-bp02.html) | Partially Implemented | Medium | The template used managed services without a detector or response for sustained PDF creation failures. |
| [REL07-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel07-bp03.html) | Partially Implemented | Low | Lambda and on-demand DynamoDB could adapt to demand. Scaling headroom was unmeasured. |
| [REL07-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel07-bp04.html) | Not Implemented | Low | Sequential and three-way requests exercised correctness without collecting throughput or latency under load. |
| [REL08-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp01.html) | Partially Implemented | Low | Packaging and verification were scripted. Release and rollback required separate operator actions. |
| [REL08-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp02.html) | Partially Implemented | Medium | The verifier checked customer-visible references and persisted PDFs when invoked by an operator. |
| [REL08-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp03.html) | Not Implemented | Medium | The workflow verifier covered repeats and invalid input. Deployment-time outage and recovery checks were missing. |
| [REL08-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp04.html) | Partially Implemented | Low | The template deployed one function without a published version or alias for controlled promotion. |
| [REL08-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp05.html) | Partially Implemented | Low | Infrastructure and packaging used code. An operator ran the deployment verification separately. |
| [REL09-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp01.html) | Partially Implemented | Medium | Synthetic orders could be recreated and S3 stored versions. Previously issued random references depended on retained objects. |
| [REL09-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp02.html) | Cannot Determine | — | The bucket blocked public access and the workload role was scoped. Account-side restore roles and backup auditing were unverified. |
| [REL09-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp03.html) | Partially Implemented | Medium | S3 versioning was enabled. The isolated orders table had no configured point-in-time recovery or backup plan. |
| [REL09-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp04.html) | Cannot Determine | — | The verifier inspected versions written by an invocation. A restore rehearsal was outside the available evidence. |
| [REL09-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp05.html) | Not Applicable | — | The inputs were generated fixtures, and the isolated bucket expired the derived PDFs. |
| [REL10-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel10-bp01.html) | Implemented | — | Regional managed Lambda, DynamoDB, and S3 avoid a customer-managed single-AZ placement. |
| [REL10-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel10-bp02.html) | Not Applicable | — | The temporary Regional scope did not define a workload-operated failover location. |
| [REL10-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel10-bp03.html) | Not Applicable | — | The reviewed stack handled synthetic records in one environment. A production cell architecture was outside scope. |
| [REL11-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp01.html) | Partially Implemented | Medium | An operator could check label creation. The baseline had no distinct signal for handled dependency failures. |
| [REL11-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp02.html) | Partially Implemented | Low | The workflow used Regional managed services and S3 versions. A second deployable location and switchover were untested. |
| [REL11-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp03.html) | Partially Implemented | Low | Lambda ran the operation without durable local state. A lasting dependency failure returned a handled error. |
| [REL11-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp04.html) | Not Applicable | — | The isolated stack had no customer-operated traffic shift or incident-time failover requirement. |
| [REL11-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp05.html) | Partially Implemented | Low | Managed infrastructure absorbed demand changes. Failure-scenario capacity was unmeasured. |
| [REL11-BP06](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp06.html) | Not Implemented | Medium | The template lacked availability notifications. A 500-level result could be returned as a handled invocation. |
| [REL11-BP07](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel11-bp07.html) | Cannot Determine | — | The evidence supplied no service availability target for comparing the baseline architecture. |
| [REL12-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp01.html) | Cannot Determine | — | The verifier reported invocation and version-count errors. An operator investigation procedure was unverified. |
| [REL12-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp02.html) | Cannot Determine | — | The baseline contained synthetic tests. Incident history and post-incident reviews were outside the available evidence. |
| [REL12-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp03.html) | Partially Implemented | Low | A three-request concurrency case covered label correctness. Representative scaling and latency tests remained open. |
| [REL12-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp04.html) | Not Applicable | — | The temporary workflow had no service recovery commitment driving a chaos-testing program. |
| [REL12-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp05.html) | Not Applicable | — | The isolated deployment used synthetic records and carried no production incident-response exercise requirement. |
| [REL13-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html) | Cannot Determine | — | The review had no defined recovery time or data-loss objective. |
| [REL13-BP02](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp02.html) | Partially Implemented | Low | Infrastructure could be redeployed and S3 versions retained. Reseeding fixtures did not restore previously issued references. |
| [REL13-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp03.html) | Cannot Determine | — | The verifier checked label creation and replay. A timed fresh-stack restore was unverified. |
| [REL13-BP04](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp04.html) | Not Applicable | — | The isolated single-Region deployment had no recovery site. |
| [REL13-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp05.html) | Partially Implemented | Low | The template and fixture generator supported recovery steps that an operator had to run separately. |

</details>
