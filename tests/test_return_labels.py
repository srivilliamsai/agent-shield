from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
from threading import Lock
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError, ReadTimeoutError
import pytest


ORDER = {"orderId": "42", "amount": 249, "_authenticated_customer_id": "demo-customer"}


def storage_error(status):
    return ClientError(
        {"ResponseMetadata": {"HTTPStatusCode": status}, "Error": {"Code": str(status)}},
        "PutObject",
    )


@pytest.fixture
def label_service():
    locks = Lock()
    stored = {}
    s3 = Mock()
    dynamodb = Mock()
    orders = dynamodb.Table.return_value
    orders.get_item.return_value = {"Item": {"customer_id": "demo-customer", "total": 249}}

    def put_object(*, Bucket, Key, Body, ContentType, IfNoneMatch):
        assert IfNoneMatch == "*"
        assert ContentType == "application/pdf"
        assert Body.startswith(b"%PDF")
        with locks:
            if Key in stored:
                raise storage_error(412)
            stored[Key] = Body

    s3.put_object.side_effect = put_object
    handler_path = Path(__file__).resolve().parents[1] / "tool-lambdas/return-label-generator/lambda_function.py"
    spec = importlib.util.spec_from_file_location("return_label_generator", handler_path)
    module = importlib.util.module_from_spec(spec)
    with patch("boto3.client", return_value=s3), patch("boto3.resource", return_value=dynamodb):
        spec.loader.exec_module(module)
    return module.lambda_handler, s3, orders, stored


def test_sequential_retries_share_one_label(label_service):
    invoke, _, _, stored = label_service
    results = [invoke(ORDER, None) for _ in range(3)]

    assert results[0]["statusCode"] == 200
    assert results[0] == results[1] == results[2]
    assert len(stored) == 1
    reference = json.loads(results[0]["body"])["return_label_url"].rsplit("/", 1)[-1]
    assert f"return-labels/{reference}.pdf" in stored


def test_concurrent_retries_store_one_pdf(label_service):
    invoke, _, _, stored = label_service
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda _: invoke(ORDER, None), range(3)))

    assert results[0]["statusCode"] == 200
    assert results[0] == results[1] == results[2]
    assert len(stored) == 1


def test_order_id_is_normalized_for_the_label_key(label_service):
    invoke, _, orders, stored = label_service
    first = invoke(ORDER, None)
    equivalent = invoke(dict(ORDER, orderId="00042"), None)
    different = invoke(dict(ORDER, orderId="43"), None)

    assert json.loads(first["body"])["return_label_url"] == json.loads(equivalent["body"])["return_label_url"]
    assert different["statusCode"] == 200
    assert orders.get_item.call_args_list[1].kwargs == {"Key": {"orderId": 42}}
    assert len(stored) == 2


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"_authenticated_customer_id": "other-demo-customer"}, 403),
        ({"_authenticated_customer_id": ""}, 403),
        ({"amount": 250}, 400),
        ({"amount": "nan"}, 400),
    ],
)
def test_rejected_requests_never_write_to_s3(label_service, changes, status):
    invoke, s3, _, stored = label_service

    assert invoke(dict(ORDER, **changes), None)["statusCode"] == status
    assert not stored
    s3.put_object.assert_not_called()


def test_conditional_conflict_is_retried_once(label_service):
    invoke, s3, _, stored = label_service
    put_object = s3.put_object.side_effect

    def conflict_once(**kwargs):
        if s3.put_object.call_count == 1:
            raise storage_error(409)
        return put_object(**kwargs)

    s3.put_object.side_effect = conflict_once

    assert invoke(ORDER, None)["statusCode"] == 200
    assert s3.put_object.call_count == 2
    assert len(stored) == 1


@pytest.mark.parametrize(("status", "attempts"), [(409, 2), (503, 1)])
def test_storage_failures_return_an_error(label_service, status, attempts):
    invoke, s3, _, stored = label_service
    s3.put_object.side_effect = storage_error(status)

    assert invoke(ORDER, None)["statusCode"] == 500
    assert s3.put_object.call_count == attempts
    assert not stored


def test_retry_after_a_lost_write_response_uses_the_original_label(label_service):
    invoke, s3, _, stored = label_service
    put_object = s3.put_object.side_effect

    def lose_first_response(**kwargs):
        put_object(**kwargs)
        raise ReadTimeoutError(endpoint_url="https://s3.example.test")

    s3.put_object.side_effect = lose_first_response
    assert invoke(ORDER, None)["statusCode"] == 500
    assert len(stored) == 1

    s3.put_object.side_effect = put_object
    result = invoke(ORDER, None)
    assert result["statusCode"] == 200
    reference = json.loads(result["body"])["return_label_url"].rsplit("/", 1)[-1]
    assert list(stored) == [f"return-labels/{reference}.pdf"]
