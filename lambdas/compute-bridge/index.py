"""Lambda Bridge: Bedrock Agent → ECS with JWT auth.
Demonstrates how to forward Lambda-limited tasks to ECS for heavy processing.

This is a TEMPLATE — replace the mock ECS URL, JWT keys, and processing
logic with your actual ECS service endpoint and auth configuration."""

import json
import logging
import os
import time

import boto3
import jwt

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Configuration — store in Secrets Manager / Parameter Store in production
ECS_SERVICE_URL = os.environ.get("ECS_SERVICE_URL", "https://compute.internal:8080/process")
JWT_PRIVATE_KEY = os.environ.get("JWT_PRIVATE_KEY", "")  # RS256 private key
JWT_AUDIENCE = os.environ.get("JWT_AUDIENCE", "ecs-compute-service")
JWT_ISSUER = os.environ.get("JWT_ISSUER", "bedrock-bridge-lambda")
TOKEN_EXPIRY_SECONDS = 300  # 5 minutes

ecs = boto3.client("ecs")
CLUSTER = os.environ.get("ECS_CLUSTER", "agent-cluster")
TASK_DEFINITION = os.environ.get("ECS_TASK_DEFINITION", "compute-agent")


def issue_jwt(session_id: str, agent_name: str) -> str:
    """Issue a signed JWT for the downstream ECS service."""
    payload = {
        "sub": agent_name,
        "aud": JWT_AUDIENCE,
        "iss": JWT_ISSUER,
        "iat": int(time.time()),
        "exp": int(time.time()) + TOKEN_EXPIRY_SECONDS,
        "jti": f"{session_id}-{int(time.time())}",
        "claims": {
            "session_id": session_id,
            "agent_name": agent_name,
        },
    }

    if JWT_PRIVATE_KEY:
        return jwt.encode(payload, JWT_PRIVATE_KEY, algorithm="RS256")
    else:
        # Development fallback — unsigned JWT (DO NOT USE IN PRODUCTION)
        logger.warning("No JWT_PRIVATE_KEY set — using unsigned token (dev only)")
        return jwt.encode(payload, "", algorithm="none")


def run_ecs_task(session_id: str, task_payload: dict) -> dict:
    """Start a long-running ECS task and return tracking info."""
    response = ecs.run_task(
        cluster=CLUSTER,
        taskDefinition=TASK_DEFINITION,
        launchType="FARGATE",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": os.environ.get("SUBNETS", "").split(","),
                "securityGroups": os.environ.get("SECURITY_GROUPS", "").split(","),
                "assignPublicIp": "DISABLED",
            }
        },
        overrides={
            "containerOverrides": [{
                "name": "compute-agent",
                "environment": [
                    {"name": "SESSION_ID", "value": session_id},
                    {"name": "PAYLOAD", "value": json.dumps(task_payload)},
                ],
            }]
        },
    )

    task_arn = response["tasks"][0]["taskArn"]
    return {
        "task_arn": task_arn,
        "status": "processing",
        "task_id": task_arn.split("/")[-1],
    }


def lambda_handler(event: dict, context) -> dict:
    """Main handler — bridge between Bedrock Agent action group and ECS."""
    logger.info(f"Bridge event: {json.dumps(event, indent=2)}")

    action_group = event.get("actionGroup", "")
    function_name = event.get("function", "")
    parameters = event.get("parameters", [])
    params = {p.get("name"): p.get("value") for p in parameters}
    session_id = event.get("sessionId", "unknown")

    result = {}

    if function_name == "run_compute_task":
        # Pattern A: Run an ECS task (async, for > 15 min workloads)
        task_type = params.get("task_type", "default")
        task_data = json.loads(params.get("task_data", "{}"))

        token = issue_jwt(session_id, "research-coordinator")
        result = run_ecs_task(session_id, {
            "task_type": task_type,
            "data": task_data,
            "auth_token": token,
        })

    elif function_name == "call_ecs_service":
        # Pattern B: Call an ECS service (sync, for < 15 min workloads)
        endpoint = params.get("endpoint", "process")
        payload = json.loads(params.get("payload", "{}"))

        token = issue_jwt(session_id, "research-coordinator")

        # In production, use requests.post() with the JWT:
        # import requests
        # response = requests.post(
        #     f"{ECS_SERVICE_URL}/{endpoint}",
        #     headers={"Authorization": f"Bearer {token}"},
        #     json=payload,
        #     timeout=300,
        # )
        # result = response.json()

        result = {
            "status": "simulated",
            "message": "ECS service call simulated — replace with actual HTTP call",
            "endpoint": endpoint,
            "token_preview": token[:20] + "...",
        }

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

    logger.info(f"Bridge response: {json.dumps(response, indent=2)}")
    return response