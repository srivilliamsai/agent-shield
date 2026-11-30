# Operations

## Local checks

Run the tests from the repository root using the dependencies in the [README](../README.md#run-the-tests). The launcher tests exercise configuration, credential isolation, and containment failure paths. The return-label tests render real PDFs while simulating the AWS calls and verifying write counts and failure handling. [Launcher tests](../tests/test_box_runtime.py) · [Label tests](../tests/test_return_labels.py)

On Linux ARM64 with Box's namespace and mount support, run the boundary probes against an extracted Runtime archive. Preserve the executable modes of the bundled Box binary, its helpers, and the native Python extensions.

```bash
python3 scripts/test-box-boundaries.py /path/to/extracted/agent-bundle
```

The probe uses synthetic credentials. It checks scratch writes, protected file and network access, and the egress policy in the environment where you run it. Confirm the same boundary behavior on Runtime after changing Box, its packaging, or its platform settings. [Boundary test script](../scripts/test-box-boundaries.py) · [Pinned runtime packaging](../cdk/stacks/main_stack.py)

## Deployed smoke checks

Use synthetic orders and a fresh browser session after a deployment.

1. Sign in as `john.smith` and look up order `12345`. Verify that its product and amount match the seeded record.
2. Request details for order `67890` in the same account. Verify that the other customer's order data stays inaccessible.
3. Check eligibility for order `12345` and ask for a return label in the same conversation. Repeat the label request and confirm the same reference. An authorized operator can check the corresponding S3 key and object versions.
4. Ask to return the seeded order `99999`. Its total exceeds $500 and the workflow should require human follow-up. Check for a case ID only after the case tool succeeds.
5. Exercise a follow-up message to confirm that conversation state survives separate Box turns. Sign out and start a new session to confirm that the prior conversation is unavailable in the new session.

The return-label review also records a direct Lambda test with concurrent retries and rejected requests. [AWS verification](well-architected-review.md#aws-verification)

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Cognito sign-in or callback fails | Match the frontend's domain, app client, and redirect origin to the configured user pool. Use the exact `localhost` URL registered for the app client. |
| Agent reply arrives late or the API times out | Check Regional API Gateway integration quota and the deployed stage. The Box turn deadline is 75 seconds, the API integration is 90 seconds, the SDK read timeout is 100 seconds, and the BFF Lambda timeout is 120 seconds. Inspect the failing layer before changing a timeout. |
| Box start or egress failure | Check Runtime V2, the Linux ARM64 bundle and executable permissions, then compare the failing host, method, and path with the generated policy. OS namespace failures require compatible runtime configuration. |
| Gateway returns a denial | Check the Cognito token, the policy engine attachment and active policies, and the session header. For a return label, check the amount and the prior eligibility response for the same order. |
| Gateway returns a conflict after a policy update | Policy changes can invalidate a session. Sign out, sign in, and repeat the eligibility step in the new conversation. |
| A prior conversation refusal keeps recurring | Start a new session to distinguish persisted state from a policy or infrastructure problem. |
| Company policy search fails | Check the configured Knowledge Base ID, its Region, and the policy Lambda's retrieval permissions. |

## Observe and release

Use CloudWatch logs for the BFF, Runtime, interceptor, and tool Lambdas. The stack configures REST API stage tracing and WAF metrics. Use authorized operators to review CloudWatch Transaction Search if enabled in the account. The Box worker runs with OTEL export disabled and its per-turn decision files are cleared with the private scratch state.

Track whether the customer action succeeded alongside HTTP status and Lambda invocation errors. Some tool failures return a handled response, so the invocation error metric alone can miss them. The review records the open work on outcome alarms, failure tests, retention, and capacity. [Reliability backlog](well-architected-review.md#remaining-reliability-work)

Review the CDK diff in the target environment and keep the last deployed source and artifact version available for rollback. Compare state changes before redeploying an older version. Use synthetic accounts until request logging, missing-identity handling, and data retention have been reviewed for real traffic. The Gateway interceptor currently logs the incoming event, which can include authorization headers and customer data. Redact those fields before handling customer records. [Deployment](deployment.md) · [Interceptor source](../cdk/lambdas/gateway_interceptor/handler.py)
