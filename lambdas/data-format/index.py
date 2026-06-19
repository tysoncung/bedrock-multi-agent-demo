"""Data format Lambda handler for Bedrock Agent action group.
Provides data transformation and formatting capabilities."""

import json
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def format_as_table(data: list[dict]) -> str:
    """Format a list of dicts as a markdown table."""
    if not data:
        return "(empty)"

    headers = list(data[0].keys())
    header_row = "| " + " | ".join(headers) + " |"
    separator = "| " + " | ".join(["---"] * len(headers)) + " |"
    rows = []
    for item in data:
        row = "| " + " | ".join(str(item.get(h, "")) for h in headers) + " |"
        rows.append(row)

    return "\n".join([header_row, separator] + rows)


def format_as_bullets(items: list[str]) -> str:
    """Format a list as markdown bullet points."""
    return "\n".join(f"- {item}" for item in items)


def lambda_handler(event: dict, context) -> dict:
    """Handle Bedrock Agent action group: format_data function."""
    logger.info(f"Received event: {json.dumps(event, indent=2)}")

    action_group = event.get("actionGroup", "")
    function_name = event.get("function", "")
    parameters = event.get("parameters", {})
    query_params = {p.get("name"): p.get("value") for p in parameters} if parameters else {}

    result = {}

    if function_name == "format_data":
        data_type = query_params.get("data_type", "text")
        content = query_params.get("content", "[]")
        format_style = query_params.get("format_style", "bullets")

        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            data = [{"content": content}]

        if format_style == "table":
            result["formatted"] = format_as_table(data)
        elif format_style == "bullets":
            items = [item.get("content", str(item)) if isinstance(item, dict) else str(item) for item in data]
            result["formatted"] = format_as_bullets(items)
        else:
            result["formatted"] = content

    else:
        result = {"error": f"Unknown function: {function_name}"}

    response = {
        "messageVersion": "1.0",
        "response": {
            "actionGroup": action_group,
            "function": function_name,
            "functionResponse": {
                "responseBody": {
                    "application/json": {
                        "body": json.dumps(result),
                    }
                }
            },
        },
    }

    logger.info(f"Response: {json.dumps(response, indent=2)}")
    return response