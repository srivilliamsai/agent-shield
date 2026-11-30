"""Exercise the demo Lambda on AWS with synthetic orders and count stored PDFs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import uuid

import boto3


def run_demo(stack, region, mode):
    session = boto3.Session(region_name=region)
    cloudformation = session.client("cloudformation")
    outputs = cloudformation.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    resources = {output["OutputKey"]: output["OutputValue"] for output in outputs}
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
        result = json.load(response["Payload"])
        if response.get("FunctionError"):
            raise RuntimeError("The Lambda runtime reported an invocation error.")
        return result["statusCode"], json.loads(result["body"])

    def stored_versions():
        return {
            (version["Key"], version["VersionId"])
            for page in paginator.paginate(Bucket=resources["LabelBucket"], Prefix="return-labels/")
            for version in page.get("Versions", [])
        }

    def summarize(results, previous_versions):
        if any(status != 200 for status, _ in results):
            raise RuntimeError(f"Expected successful label requests, got {[status for status, _ in results]}.")
        references = [body["return_label_url"].rsplit("/", 1)[-1] for _, body in results]
        expected_keys = {f"return-labels/{reference}.pdf" for reference in references}
        new_versions = stored_versions() - previous_versions
        if {key for key, _ in new_versions} != expected_keys:
            raise RuntimeError("The PDFs written to S3 do not match the returned label references.")
        return {"requests": len(results), "distinct_references": len(set(references)), "new_pdf_versions": len(new_versions)}

    order = seed_order()
    versions = stored_versions()
    sequential = summarize([invoke(order) for _ in range(3)], versions)
    expected_count = 3 if mode == "before" else 1
    if sequential["distinct_references"] != expected_count or sequential["new_pdf_versions"] != expected_count:
        raise RuntimeError(f"Unexpected sequential retry result: {sequential}")
    evidence = {"mode": mode, "region": region, "sequential": sequential}

    if mode == "after":
        order = seed_order()
        versions = stored_versions()
        with ThreadPoolExecutor(max_workers=3) as executor:
            concurrent = summarize(list(executor.map(invoke, [order] * 3)), versions)
        if concurrent["distinct_references"] != 1 or concurrent["new_pdf_versions"] != 1:
            raise RuntimeError(f"Unexpected concurrent retry result: {concurrent}")
        evidence["concurrent"] = concurrent

        order = seed_order()
        versions = stored_versions()
        wrong_customer, _ = invoke(dict(order, _authenticated_customer_id="other-demo-customer"))
        wrong_amount, _ = invoke(dict(order, amount=250))
        if (wrong_customer, wrong_amount) != (403, 400) or stored_versions() != versions:
            raise RuntimeError("A rejected request returned the wrong status or created a PDF.")
        evidence["rejected"] = {"wrong_customer": wrong_customer, "wrong_amount": wrong_amount, "new_pdf_versions": 0}

    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("before", "after"))
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--stack", default="agent-shield-hackathon")
    args = parser.parse_args()
    print(json.dumps(run_demo(args.stack, args.region, args.mode), indent=2))
