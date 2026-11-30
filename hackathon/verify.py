"""Capture return-label verification results from an isolated AWS demo stack."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import uuid

import boto3


def run_demo(stack, region, mode, profile=None):
    revisions = Path(__file__).with_name("revisions.tsv").read_text(encoding="utf-8")
    expected_revision = {
        phase: blob if commit == "-" else commit
        for phase, commit, blob in map(str.split, revisions.splitlines())
    }[mode]

    session = boto3.Session(region_name=region, profile_name=profile)
    cloudformation = session.client("cloudformation")
    outputs = cloudformation.describe_stacks(StackName=stack)["Stacks"][0].get("Outputs", [])
    resources = {output["OutputKey"]: output["OutputValue"] for output in outputs}
    required = {"FunctionName", "OrdersTable", "LabelBucket", "SourceRevision"}
    missing = required - resources.keys()
    if missing:
        raise RuntimeError(f"The demo stack is missing outputs: {', '.join(sorted(missing))}.")
    if resources["SourceRevision"] != expected_revision:
        raise RuntimeError(f"The stack's source identifier does not match the pinned {mode} handler.")

    orders = session.resource("dynamodb").Table(resources["OrdersTable"])
    lambda_client = session.client("lambda")
    paginator = session.client("s3").get_paginator("list_object_versions")

    def seed_order():
        order_id = uuid.uuid4().int % 10**15 + 1
        orders.put_item(
            Item={"orderId": order_id, "customer_id": "demo-customer", "total": 249},
            ConditionExpression="attribute_not_exists(orderId)",
        )
        return {"orderId": str(order_id), "_authenticated_customer_id": "demo-customer", "amount": 249}

    def invoke(event):
        response = lambda_client.invoke(
            FunctionName=resources["FunctionName"],
            InvocationType="RequestResponse",
            Payload=json.dumps(event).encode(),
        )
        with response["Payload"] as payload:
            result = json.load(payload)
        if response.get("FunctionError"):
            raise RuntimeError("The Lambda runtime reported an invocation error.")
        return result["statusCode"], json.loads(result["body"])

    def stored_versions():
        return {
            (version["Key"], version["VersionId"])
            for page in paginator.paginate(Bucket=resources["LabelBucket"], Prefix="return-labels/")
            for version in page.get("Versions", [])
        }

    def summarize(results, previous_versions, expected_count):
        statuses = [status for status, _ in results]
        if statuses != [200, 200, 200]:
            raise RuntimeError(f"Expected three successful label requests, got {statuses}.")
        references = [body["return_label_url"].rsplit("/", 1)[-1] for _, body in results]
        expected_keys = {f"return-labels/{reference}.pdf" for reference in references}
        new_versions = stored_versions() - previous_versions
        if any(version_id == "null" for _, version_id in new_versions):
            raise RuntimeError("An unversioned PDF was written. Check S3 versioning before running again.")
        if {key for key, _ in new_versions} != expected_keys:
            raise RuntimeError("The PDFs written to S3 do not match the returned label references.")
        if len(set(references)) != expected_count or len(new_versions) != expected_count:
            raise RuntimeError(
                f"Expected {expected_count} distinct references and PDF versions, "
                f"got {len(set(references))} references and {len(new_versions)} versions."
            )
        return {
            "requests": len(results),
            "distinct_references": len(set(references)),
            "new_pdf_versions": len(new_versions),
        }

    sequential_order = seed_order()
    if mode == "after":
        concurrent_order = seed_order()
        rejected_order = seed_order()

    versions = stored_versions()
    sequential = summarize([invoke(sequential_order) for _ in range(3)], versions, 3 if mode == "before" else 1)
    evidence = {
        "mode": mode,
        "region": region,
        "sequential": sequential,
    }

    if mode == "after":
        versions = stored_versions()
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(invoke, [concurrent_order] * 3))
        evidence["concurrent"] = summarize(results, versions, 1)

        versions = stored_versions()
        wrong_customer, _ = invoke(dict(rejected_order, _authenticated_customer_id="other-demo-customer"))
        wrong_amount, _ = invoke(dict(rejected_order, amount=250))
        if (wrong_customer, wrong_amount) != (403, 400) or stored_versions() != versions:
            raise RuntimeError("A rejected request returned the wrong status or changed the stored PDF versions.")
        evidence["rejected"] = {"wrong_customer": wrong_customer, "wrong_amount": wrong_amount, "new_pdf_versions": 0}

    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("before", "after"))
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--stack", default="agent-shield-hackathon")
    parser.add_argument("--profile")
    args = parser.parse_args()
    print(json.dumps(run_demo(args.stack, args.region, args.mode, args.profile), indent=2))
