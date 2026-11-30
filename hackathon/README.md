# Agent Shield hackathon deployment

The demo runs the existing return-label tool on AWS Lambda with a DynamoDB orders table and a private S3 bucket. It uses synthetic orders and IAM-authenticated invocation. The return-label result contains a demo reference. The verifier checks the corresponding PDF directly in S3.

## Deploy and capture evidence

Use an authorized AWS sandbox account in `us-east-1`. AWS CloudShell has the AWS CLI and SAM CLI. Run from the project root. Use the two prepared artifacts under `hackathon/.build/` or rebuild the fixed package with `bash hackathon/package.sh`.

1. Deploy the saved baseline ZIP, then save the AWS result.

   ```bash
   cp hackathon/.build/return-label.zip hackathon/.build/fixed.zip
   cp hackathon/.build/baseline.zip hackathon/.build/return-label.zip
   sam deploy --template-file hackathon/template.yaml --stack-name agent-shield-hackathon \
     --region us-east-1 --resolve-s3 --capabilities CAPABILITY_IAM
   python3 hackathon/verify.py before | tee hackathon/.build/aws-before.json
   ```

2. Deploy the fixed artifact to the same stack, then run the sequential, concurrent and rejection checks.

   ```bash
   cp hackathon/.build/fixed.zip hackathon/.build/return-label.zip
   sam deploy --template-file hackathon/template.yaml --stack-name agent-shield-hackathon \
     --region us-east-1 --resolve-s3 --capabilities CAPABILITY_IAM
   python3 hackathon/verify.py after | tee hackathon/.build/aws-after.json
   ```

3. Read both JSON results before recording. The AWS verifier is designed for one run at a time against this dedicated demo stack. It seeds fresh synthetic records and counts added S3 versions. Operator permissions cover reading stack outputs, writing demo orders, invoking the stack function and listing versions in its label bucket.

The review report, evidence ledger, and submission draft stay in the local workspace.

## Local verification

`hackathon/.build/local-evidence.json` records a run of both packaged handlers with real PDF generation and simulated DynamoDB and S3. Three identical baseline requests generated three PDFs. Three identical requests after the fix generated one PDF, both sequentially and concurrently.

```bash
python3 -m pytest tests/test_return_labels.py
```

The fix applies to labels issued by the updated handler. Legacy randomly keyed PDFs follow the bucket's existing retention.
