# AWS Well-Architected Review

## Scope

On November 30, 2026, the Agent Toolkit for AWS evaluated the **Reliability** pillar for the Agent Shield return-label workflow. The reviewed workload generated a PDF in AWS Lambda after validating a synthetic order in DynamoDB, then stored the result in a versioned private S3 bucket. The source and infrastructure review covered all 63 Reliability practices across 13 capabilities. Ten sampled AWS documentation checks passed.

The subsequent AWS verification used an isolated single-Region stack and synthetic data. It measured the return-label Lambda and its S3 side effects. The broader AgentCore chat stack and the other Well-Architected pillars need separate assessment. [AWS Reliability pillar](https://docs.aws.amazon.com/wellarchitected/latest/framework/reliability.html)

## Finding implemented

**REL04-BP04, make mutating operations idempotent.** The original handler generated a random reference on every valid call. When a client repeated the same request, it stored another PDF and returned a different reference.

The current handler derives a stable key from the verified order owner and normalized order ID. S3 accepts a conditional write only when that key is absent. A replay can return the same reference when the file already exists. A conditional write conflict gets one additional attempt. The handler validates customer and amount before rendering or writing the PDF. [AWS idempotency guidance](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel04-bp04.html) · [Return-label handler](../tool-lambdas/return-label-generator/lambda_function.py)

## AWS verification

The baseline and updated Lambda packages were deployed in `us-east-1`. Each valid test group used a fresh synthetic order. The verifier counted distinct returned references and new PDF versions in S3.

| Build | Requests | Distinct references | New S3 PDF versions |
| --- | --- | --- | --- |
| Baseline | 3 identical sequential requests | 3 | 3 |
| Updated | 3 identical sequential requests | 1 | 1 |
| Updated | 3 identical concurrent requests | 1 | 1 |

The updated handler returned 403 for the wrong customer and 400 for an amount that did not match the stored order. Those two rejected requests together created zero new PDFs. The measured behavior establishes the retry property for the tested workload and request counts.

The repository's return-label tests cover equivalent order identifiers, concurrent writes, storage failures, lost write responses, and rejected inputs. Run them with the setup in the [README](../README.md#run-the-tests). [Return-label tests](../tests/test_return_labels.py)

## Remaining reliability work

| Finding | Status | Acceptance evidence |
| --- | --- | --- |
| Distinguish dependency failures from a missing order | Open | A simulated DynamoDB dependency failure returns a documented retryable result within explicit client timeouts. [REL05-BP05](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel05-bp05.html) |
| Integrate resilience checks into releases | Open | A failed smoke or failure-injection test blocks promotion, and an operator can recover with a tested rollback. [REL08-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel08-bp03.html) |
| Recover issued label references | Partial | The stable key can be derived again. Document retention and test restoring the required S3 version, including references issued before the change. [REL09-BP01](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel09-bp01.html) |
| Monitor business outcomes | Open | Record successful creations, replay reuse, and failures. Demonstrate that a simulated failure triggers the configured notification. [REL06-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel06-bp03.html) |
| Establish capacity limits | Open | Run a representative load test against an agreed traffic target and record latency and throttling. [REL12-BP03](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel12-bp03.html) |

Retries still render a PDF before the conditional S3 call. Measure that cost under representative traffic before adding a separate read or deduplication store. The [system design](system-design.md#return-label-workflow) describes the current contract and the [operations guide](operations.md) describes verification of the broader application.
