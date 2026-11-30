# Reproduce the return-label results on AWS

This demo exercises the return-label handler through direct IAM-authorized Lambda invocations. It uses generated DynamoDB orders and counts actual PDF object versions in a private S3 bucket. The handler returns a demo reference. Verification checks the stored object rather than opening that URL.

## Tested handler versions

| Phase | Source | Handler Git blob |
| --- | --- | --- |
| Before | Archived pre-fix Lambda package used for the recorded baseline | `603482a48a04ffa8c32dc56300da18f8d29c2ce5` |
| After | [Agent Shield at `5614906`](https://github.com/srivilliamsai/agent-shield/tree/561490637f06bb44821024ee7cf4ab858ae1d9ea) | `64f7a78c2707d91074380fd1593562cf1d5ffd4b` |

Packaging verifies the handler bytes against the recorded blob ID. For the baseline, supply the archived Lambda ZIP containing `lambda_function.py`. For the improved build, the script reads the handler from the pinned Agent Shield commit. Both builds use the pinned PDF dependencies. The baseline uses the Lambda runtime’s SDK, and the improved package includes its pinned SDK. [Recorded baseline](evidence/aws-before.json) · [Recorded improvement](evidence/aws-after.json)

## Deploy and measure

Use an AWS sandbox account you are authorized to deploy to. Run from a full Git clone of Agent Shield with Git, Bash, Zip, Unzip, Python 3.12 with pip, AWS CLI, and AWS SAM CLI. If you use a named AWS profile, export `AWS_PROFILE` for all commands. Confirm the AWS CLI identity before deploying. [SAM deployment options](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-deploy.html)

```bash
aws sts get-caller-identity
mkdir -p hackathon/.build
python3.12 -m venv hackathon/.build/venv
source hackathon/.build/venv/bin/activate
python -m pip install -c hackathon/constraints.txt boto3
```

1. Build and deploy the baseline if you have the original test archive. Set `baseline_zip` to its path. You can review the recorded results and run the improved build in step 2 with a public clone.

   ```bash
   baseline_zip=/path/to/recorded-baseline.zip
   bash hackathon/package.sh before "$baseline_zip" &&
     revision=$(cat hackathon/.build/source-revision) &&
     sam deploy --template-file hackathon/template.yaml --stack-name agent-shield-hackathon \
       --region us-east-1 --resolve-s3 --capabilities CAPABILITY_IAM \
       --parameter-overrides "ParameterKey=SourceRevision,ParameterValue=$revision"
   ```

   On a new stack, allow 15 minutes for S3 versioning to propagate before the first write. Then save the three sequential results. [S3 versioning guidance](https://docs.aws.amazon.com/AmazonS3/latest/userguide/manage-versioning-examples.html)

   ```bash
   python hackathon/verify.py before > hackathon/.build/aws-before.json &&
     cat hackathon/.build/aws-before.json
   ```

2. Build and deploy the improved handler, using the same stack if you ran the baseline. On a fresh stack, allow the same 15 minutes for S3 versioning to propagate before running the verifier.

   ```bash
   bash hackathon/package.sh after &&
     revision=$(cat hackathon/.build/source-revision) &&
     sam deploy --template-file hackathon/template.yaml --stack-name agent-shield-hackathon \
       --region us-east-1 --resolve-s3 --capabilities CAPABILITY_IAM \
       --parameter-overrides "ParameterKey=SourceRevision,ParameterValue=$revision"
   ```

   ```bash
   python hackathon/verify.py after > hackathon/.build/aws-after.json &&
     cat hackathon/.build/aws-after.json
   ```

| Scenario | Requests | Distinct label references | New PDF versions |
| --- | --- | --- | --- |
| Before, sequential | 3 | 3 | 3 |
| After, sequential | 3 | 1 | 1 |
| After, concurrent | 3 | 1 | 1 |
| After, wrong customer and wrong amount | 2 | 0 | 0 |

The verifier checks that the stack declares the pinned source identifier for the selected phase. The final two requests should return 403 and 400, respectively. Run one verifier at a time, with no other traffic to the demo stack. A fresh-order lookup can occasionally miss while DynamoDB replicates the new row. If the verifier reports 404 on a fresh fixture, repeat that verification phase.

## Permissions and cleanup

The Lambda role can read the demo orders table, write the label prefix in the demo bucket, and send Lambda logs to CloudWatch. There is no public endpoint. For a verification-only role, scope `cloudformation:DescribeStacks` to the demo stack, `dynamodb:PutItem` to its orders table, `lambda:InvokeFunction` to its function, and `s3:ListBucketVersions` to its label bucket. The deployment role also needs permission to provision the resources in the SAM template.

After saving the evidence, open the stack's **Outputs** in CloudFormation. If you no longer need the synthetic data, empty only the S3 bucket named by **LabelBucket**, including all versions and delete markers. Then delete the demo stack. The stack owns the orders table, Lambda function, and demo log group. [Emptying a versioned bucket](https://docs.aws.amazon.com/AmazonS3/latest/userguide/empty-bucket.html)

```bash
sam delete --stack-name agent-shield-hackathon --region us-east-1
```
