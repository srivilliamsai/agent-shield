"""
Return Label Generator — generates a return shipping label after verifying
order ownership and amount. The refund is processed automatically when the
item is received back.

Security:
- _authenticated_customer_id injected by the gateway interceptor from JWT
- amount verified against the actual order total (agent can't inflate)
- order ownership verified against customer_id
"""
import hashlib
import json
import math
import os

import boto3
from botocore.exceptions import ClientError
from fpdf import FPDF
from fpdf.enums import XPos, YPos

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "robot-vacuum-return-labels")
ORDERS_TABLE_NAME = os.environ.get("ORDERS_TABLE_NAME", "Orders")
orders_table = dynamodb.Table(ORDERS_TABLE_NAME)


def lambda_handler(event, context):
    try:
        order_id = event.get("orderId")
        amount = event.get("amount")
        customer_id = event.get("_authenticated_customer_id", "")

        if not order_id:
            return _error(400, "orderId is required.")
        if amount is None:
            return _error(400, "amount is required.")
        if not customer_id:
            return _error(403, "You do not have access to this order.")

        try:
            order_key = int(order_id)
            amount = float(amount)
        except (TypeError, ValueError, OverflowError):
            return _error(400, "A valid order ID and amount are required.")
        if not math.isfinite(amount):
            return _error(400, "A valid amount is required.")

        # Look up the order to verify ownership and amount
        try:
            resp = orders_table.get_item(Key={"orderId": order_key})
        except Exception:
            return _error(404, f"Order {order_id} not found.")

        if "Item" not in resp:
            return _error(404, f"Order {order_id} not found.")

        order = resp["Item"]

        # Ownership check
        owner = order.get("customer_id")
        if not owner or str(owner) != str(customer_id):
            return _error(403, "You do not have access to this order.")

        # Amount verification — must match the actual order total
        actual_total = float(order.get("total", 0))
        if not math.isfinite(actual_total) or abs(amount - actual_total) > 0.01:
            return _error(400, f"Amount ${amount:.2f} does not match order total of ${actual_total:.2f}.")

        # Use the verified owner and DynamoDB key so equivalent order IDs share a label.
        label_identity = json.dumps([str(owner), order_key], separators=(",", ":")).encode()
        label_token = f"RET-{hashlib.sha256(label_identity).hexdigest()[:32].upper()}"
        filename = f"return-labels/{label_token}.pdf"

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        pdf.cell(200, 10, "Return Shipping Label", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(10)
        lines = (
            f"Order ID: {order_key}",
            f"Return Code: {label_token}",
            f"Refund Amount: ${actual_total:.2f} (processed on receipt)",
            "To: AnyCompany Robotics Returns Dept",
            "123 Robot Way, Seattle WA 98101",
        )
        for line in lines:
            pdf.cell(200, 10, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        _store_label(filename, bytes(pdf.output()))

        return {
            "statusCode": 200,
            "body": json.dumps({
                "orderId": order_id,
                "return_label_url": f"https://returns.anycompany-robotics.com/label/{label_token}",
                "refund_amount": actual_total,
                "message": f"Return label generated. Your refund of ${actual_total:.2f} will be processed automatically when we receive the item.",
            }),
        }
    except Exception as e:
        return _error(500, f"Unexpected error: {str(e)}")


def _store_label(filename, pdf_data):
    for attempt in range(2):
        try:
            s3.put_object(
                Bucket=BUCKET_NAME,
                Key=filename,
                Body=pdf_data,
                ContentType="application/pdf",
                IfNoneMatch="*",
            )
            return
        except ClientError as error:
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if status == 412:
                # An earlier attempt already stored the same logical label.
                return
            if status != 409 or attempt == 1:
                raise


def _error(code, msg):
    return {"statusCode": code, "body": json.dumps({"error": msg})}
