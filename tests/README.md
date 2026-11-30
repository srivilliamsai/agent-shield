# Local verification

Run `python -m pytest -q` from the repository root after installing the dependencies in the [README](../README.md#run-the-tests).

- [`test_box_runtime.py`](test_box_runtime.py) checks the launcher configuration, credential isolation, and failure behavior.
- [`test_return_labels.py`](test_return_labels.py) renders real PDFs with simulated DynamoDB and S3 clients. It covers repeated requests, concurrent writes, lost responses, and rejected inputs.

The [AWS results](../docs/well-architected-review.md#aws-verification) show the separate verification of label creation in an isolated deployment. The [operations guide](../docs/operations.md#deployed-smoke-checks) gives checks for the full chat path.
