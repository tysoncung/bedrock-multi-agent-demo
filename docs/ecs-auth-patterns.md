# ECS & Machine-to-Machine Authentication Patterns

This doc covers why and how to run Bedrock Agent workloads on ECS, and the authentication patterns required when bridging between Bedrock Agents (serverless) and ECS services (containerised).

---

## Why Run Agents on ECS?

Bedrock Agent action groups are backed by **Lambda**, which has hard limits:

| Resource | Lambda Limit | ECS/Fargate |
|----------|-------------|-------------|
| Timeout | 15 minutes | Unlimited |
| Memory | 10,240 MB | 120 GB |
| CPU | 6 vCPUs (burst) | 16 vCPUs (dedicated) |
| GPU | ❌ | ✅ (via ECS + GPU tasks) |
| Ephemeral storage | 10 GB | 200 GB |
| State persistence | ❌ (stateless) | ✅ (long-lived processes) |

**When Lambda isn't enough:**
- Heavy document processing (PDFs, images, video)
- Long-running ML inference (batch predictions, model fine-tuning)
- GPU-accelerated workloads (LLM inference, embeddings, Whisper)
- Stateful agents that maintain session context
- Integration with private VPC resources that need NAT/proxy

---

## The Bridge Pattern: Bedrock Agent → Lambda → ECS

Since Bedrock Action Groups only support Lambda as the executor, bridging to ECS requires a **Lambda bridge**:

```
Bedrock Agent
     │
     │  Invoke action group
     ▼
Lambda Bridge Function
     │
     ├── 1. Validate request
     ├── 2. Authenticate target (obtain token)
     ├── 3. Invoke ECS task or call ECS service
     └── 4. Return result to Bedrock Agent

                            ┌──────────────────────┐
                            │   ECS Cluster         │
                            │                       │
                            │  ┌─────────────────┐  │
                            │  │ Agent Service A  │◄─┼── mTLS / JWT
                            │  │ (Python/FastAPI) │  │
                            │  └─────────────────┘  │
                            │         ▲             │
                            │    mTLS │ JWT         │
                            │         ▼             │
                            │  ┌─────────────────┐  │
                            │  │ Agent Service B  │  │
                            │  │ (Python/FastAPI) │  │
                            │  └─────────────────┘  │
                            └──────────────────────┘
```

---

## Machine-to-Machine Authentication Patterns

When Bedrock Agents communicate with ECS services (or ECS services communicate with each other), there are four primary auth patterns.

### 1. IAM Roles Anywhere (Recommended for Lambda → ECS)

```
Lambda (assumes role) ─── SigV4 signed request ───► ECS Service (validates via IAM)
```

- **How**: Lambda assumes an IAM role, signs HTTP requests with SigV4. ECS Service sidecar validates the signature.
- **Pros**: Native AWS, no secret management, automatic credential rotation
- **Cons**: Requires SigV4 validation on the ECS side (custom middleware)

```python
# Lambda Bridge: Sign request with IAM
import boto3
import requests
from aws_requests_auth.boto_utils import BotoAWSRequestsAuth

def lambda_handler(event, context):
    auth = BotoAWSRequestsAuth(
        aws_host="agent-service.internal:8080",
        aws_region="us-west-2",
        aws_service="execute-api",  # or use a custom service name
    )

    response = requests.post(
        "https://agent-service.internal:8080/process",
        json={"task": event["task"]},
        auth=auth,
        timeout=300,
    )
    return response.json()
```

**FastAPI sidecar for SigV4 validation:**
```python
# FastAPI middleware on ECS
from fastapi import FastAPI, Request, HTTPException
import base64, hashlib, hmac
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

app = FastAPI()

@app.middleware("http")
async def verify_sigv4(request: Request, call_next):
    # Extract SigV4 headers
    # Validate using the Lambda execution role's credentials
    # (Requires the ECS task role to trust the Lambda role)
    # See: aws-sigv4-proxy or implement custom validation
    ...
```

### 2. JWT Token Exchange (Lambda issues tokens for ECS)

```
Bedrock Agent ──► Lambda Bridge (issues signed JWT) ──► ECS Service (validates JWT)
```

```python
# Lambda: Issue JWT for downstream ECS service
import jwt
import os
import time
from cryptography.hazmat.primitives import serialization

PRIVATE_KEY = os.environ["JWT_PRIVATE_KEY"]  # Store in Secrets Manager
PUBLIC_KEY = os.environ["JWT_PUBLIC_KEY"]    # Deployed to ECS as env or mounted

def lambda_handler(event, context):
    payload = {
        "sub": "bedrock-agent-research-coordinator",
        "aud": "ecs-compute-service",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,  # 5 minute expiry
        "claims": {
            "agent_name": event.get("agent", "unknown"),
            "session_id": event.get("session_id"),
        }
    }
    token = jwt.encode(payload, PRIVATE_KEY, algorithm="RS256")

    # Call ECS service with JWT
    response = requests.post(
        "https://compute.internal/process",
        headers={"Authorization": f"Bearer {token}"},
        json=event,
    )
    return response.json()
```

```python
# ECS Service: Validate JWT
import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

app = FastAPI()
security = HTTPBearer()
PUBLIC_KEY = open("/keys/public.pem").read()

@app.post("/process")
async def process(
    request: dict,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            PUBLIC_KEY,
            algorithms=["RS256"],
            audience="ecs-compute-service",
        )
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Verify agent is allowed
    allowed_agents = ["bedrock-agent-research-coordinator"]
    if payload["sub"] not in allowed_agents:
        raise HTTPException(status_code=403, detail="Agent not authorised")

    # Process the request...
    return {"status": "ok", "result": "processed"}
```

### 3. mTLS (Mutual TLS) — Service-to-Service on ECS

```
ECS Service A ──── (client cert) ────► ECS Service B (validates client cert)
                                        Service B ──── (server cert) ────► Service A
```

- **How**: Each service has a unique certificate. Requests are authenticated at the TLS layer.
- **Pros**: Strongest auth, works at network level, no token management
- **Cons**: PKI management overhead, certificate rotation
- **Best for**: Agent-to-agent communication within the same ECS cluster

Can be implemented with:
- **AWS Private CA** (ACM Private CA) — issue and rotate certs
- **Envoy / App Mesh** — sidecar proxies handle mTLS transparently
- **Linkerd / Istio** — service mesh with automatic mTLS

```yaml
# Task definition snippet: Envoy sidecar with mTLS
container_definitions:
  - name: app
    image: agent-service:latest
    portMappings:
      - containerPort: 8080
  - name: envoy
    image: envoyproxy/envoy:v1.30
    volumesFrom:
      - sourceContainer: app
```

### 4. Lambda → ECS (Async) with SQS

For long-running tasks (exceeding Lambda's 15-min timeout), use async invocation:

```
Bedrock Agent ──► Lambda Bridge ──► SQS ──► ECS Service (polls queue)

                              ┌──────────────────┐
                              │  ECS Cluster      │
                              │                   │
Bedrock ──► Lambda ──► SQS ──►│  Worker Service   │──► S3 (result)
                              │  (long-running)   │
                              └──────────────────┘
```

```python
# Lambda: Enqueue work, return task ID
import boto3
import json
import uuid

sqs = boto3.client("sqs")
QUEUE_URL = "https://sqs.us-west-2.amazonaws.com/123456789012/agent-tasks"

def lambda_handler(event, context):
    task_id = str(uuid.uuid4())

    sqs.send_message(
        QueueUrl=QUEUE_URL,
        MessageBody=json.dumps({
            "task_id": task_id,
            "session_id": event.get("sessionId"),
            "parameters": event.get("parameters"),
            "callback_url": f"https://api.internal/tasks/{task_id}",
        }),
    )

    # Return task ID — Bedrock Agent can be configured to poll
    return {
        "task_id": task_id,
        "status": "processing",
        "status_url": f"https://api.internal/tasks/{task_id}",
    }
```

---

## Architecture Decision: Which Pattern to Use?

| Pattern | Use Case | Complexity | Latency | Security |
|---------|----------|------------|---------|----------|
| **IAM SigV4** | Lambda → ECS (sync, < 15 min) | Medium | Low | ★★★★★ |
| **JWT Exchange** | Lambda → ECS, cross-account | Medium | Low | ★★★★☆ |
| **mTLS** | ECS Service → ECS Service | High | Very Low | ★★★★★ |
| **SQS Async** | Lambda → ECS (> 15 min tasks) | Low | High (polling) | ★★★☆☆ |

---

## Extending This Demo

To extend the demo with ECS agent support:

1. **Deploy an ECS service** (FastAPI app) in the same VPC
2. **Add a bridge Lambda** that authenticates and forwards to ECS
3. **Add a new Bedrock Agent action group** pointing to the bridge Lambda
4. **Wire it into the supervisor** as a new collaborator

See `lambdas/compute-heavy/` in this repo for a starter implementation of the bridge pattern.