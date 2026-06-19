"""Web search Lambda handler for Bedrock Agent action group.
This is a demo implementation — returns mock data for demonstration purposes.
Replace with actual API calls (e.g., SerpAPI, Brave Search, etc.) for production use."""

import json
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Mock knowledge base for the demo
MOCK_KNOWLEDGE_BASE = {
    "aws bedrock agents": {
        "summary": "Amazon Bedrock Agents enable developers to build AI agents that can orchestrate multi-step tasks using foundation models and enterprise data sources.",
        "features": [
            "Multi-agent collaboration (supervisor + worker pattern)",
            "Integration with knowledge bases (RAG)",
            "Code interpreter for data analysis workflows",
            "Guardrails for safe AI interactions",
            "Action groups for custom business logic via Lambda",
        ],
        "launch": "Generally available since April 2024",
    },
    "aws bedrock vs sagemaker": {
        "comparison": {
            "Bedrock": "Managed foundation model service with built-in agents, knowledge bases, and guardrails. Best for building AI applications quickly without managing infrastructure.",
            "SageMaker": "Full ML lifecycle platform for training, deploying, and managing custom models. Best for teams that need to train custom models or have specific MLOps requirements.",
        },
        "when_to_use_bedrock": "If you're building AI applications using existing foundation models (Claude, Llama, Mistral) and need built-in agents/RAG",
        "when_to_use_sagemaker": "If you need to train custom models, have specific MLOps pipelines, or need full control over the inference infrastructure",
    },
    "multi-agent systems": {
        "summary": "Multi-agent systems decompose complex tasks across specialised agents, each responsible for a specific capability or domain.",
        "patterns": [
            "Supervisor/Worker — one agent routes to specialised workers (used in this demo)",
            "Peer-to-peer — agents collaborate directly without a central coordinator",
            "Pipeline — agents work sequentially, each feeding into the next",
            "Debate — agents argue different positions to arrive at better answers",
        ],
        "best_practices": [
            "Give each agent one clear responsibility",
            "Craft specific instructions for each agent role",
            "Use smaller, faster models for simple worker tasks",
            "Reserve larger models for complex reasoning and coordination",
        ],
    },
}


def search_knowledge_base(query: str) -> list[dict]:
    """Search the mock knowledge base for relevant information."""
    query_lower = query.lower()
    results = []

    for topic, data in MOCK_KNOWLEDGE_BASE.items():
        if any(word in query_lower for word in topic.split()):
            results.append({
                "topic": topic,
                "relevance": "high",
                "content": json.dumps(data),
            })

    if not results:
        results.append({
            "topic": "general",
            "relevance": "low",
            "content": json.dumps({
                "note": f"No specific results found for '{query}'. This is a demo knowledge base covering: AWS Bedrock Agents, Bedrock vs SageMaker, and Multi-agent Systems."
            }),
        })

    return results


def lambda_handler(event: dict, context) -> dict:
    """Handle Bedrock Agent action group invocation."""
    logger.info(f"Received event: {json.dumps(event, indent=2)}")

    # Parse the action group invocation
    action_group = event.get("actionGroup", "")
    function_name = event.get("function", "")
    parameters = event.get("parameters", {})
    query_params = {p.get("name"): p.get("value") for p in parameters} if parameters else {}

    result = None

    if function_name == "web_search":
        query = query_params.get("query", "")
        result = search_knowledge_base(query)

    elif function_name == "data_lookup":
        topic = query_params.get("topic", "")
        result = MOCK_KNOWLEDGE_BASE.get(topic.lower(), {
            "note": f"No data found for topic: {topic}"
        })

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