#!/usr/bin/env python3
"""
Invoke the multi-agent Bedrock demo.

Usage:
    python3 scripts/invoke-demo.py --agent-id <ID> --agent-alias-id <ALIAS>
    python3 scripts/invoke-demo.py --agent-id <ID> --agent-alias-id <ALIAS> --query "Your query"
"""

import argparse
import json
import sys

try:
    import boto3
except ImportError:
    print("Error: boto3 is required. Install with: pip install boto3")
    sys.exit(1)

SAMPLE_QUERIES = [
    "Research AWS Bedrock Agents features and write a short summary",
    "Compare AWS Bedrock vs SageMaker for building AI applications",
    "What are the best practices for building multi-agent systems?",
]


def invoke_agent(agent_id: str, agent_alias_id: str, query: str, region: str = "us-west-2") -> dict:
    """Invoke a Bedrock Agent (supervisor) with multi-agent collaboration enabled."""
    client = boto3.client("bedrock-agent-runtime", region_name=region)

    try:
        response = client.invoke_agent(
            agentId=agent_id,
            agentAliasId=agent_alias_id,
            sessionId="demo-session-001",
            inputText=query,
            enableTrace=True,
        )

        completion = ""
        trace_data = []

        for event in response.get("completion", []):
            if "chunk" in event:
                chunk = event["chunk"]
                if "bytes" in chunk:
                    completion += chunk["bytes"].decode("utf-8")
            if "trace" in event:
                trace_data.append(event["trace"])

        return {
            "completion": completion,
            "traces": trace_data,
        }

    except Exception as e:
        return {"error": str(e)}


def format_trace_summary(traces: list) -> str:
    """Extract key trace information for display."""
    summary = []
    for t in traces:
        if "agentAliasId" in str(t):
            # Extract agent collaboration info from traces
            trace_str = json.dumps(t, default=str)
            if "collaboration" in trace_str.lower():
                summary.append("↻ Multi-agent collaboration event detected")
    return "\n".join(summary)


def main():
    parser = argparse.ArgumentParser(description="Invoke the Bedrock multi-agent demo")
    parser.add_argument("--agent-id", required=True, help="Supervisor Agent ID")
    parser.add_argument("--agent-alias-id", required=True, help="Supervisor Agent Alias ID")
    parser.add_argument("--query", help="Query to send to the agent")
    parser.add_argument("--region", default=None, help="AWS region")
    args = parser.parse_args()

    query = args.query
    if not query:
        print("No query provided. Select a sample query:")
        for i, q in enumerate(SAMPLE_QUERIES, 1):
            print(f"  {i}. {q}")
        print(f"  {len(SAMPLE_QUERIES) + 1}. Custom query")
        choice = input("\nSelect (1-4): ").strip()
        try:
            idx = int(choice) - 1
            if idx < len(SAMPLE_QUERIES):
                query = SAMPLE_QUERIES[idx]
            else:
                query = input("Enter your query: ").strip()
        except ValueError:
            query = SAMPLE_QUERIES[0]

    print(f"\n{'='*60}")
    print(f"🤖 Invoking multi-agent system...")
    print(f"📝 Query: {query}")
    print(f"{'='*60}\n")

    result = invoke_agent(args.agent_id, args.agent_alias_id, query, args.region)

    if "error" in result:
        print(f"❌ Error: {result['error']}")
        sys.exit(1)

    print("📊 Agent Traces:")
    print("-" * 40)
    traces = format_trace_summary(result.get("traces", []))
    print(traces if traces else "  (no trace details available — enable tracing in Bedrock config)")

    print("\n📋 Final Response:")
    print("-" * 40)
    print(result.get("completion", "(empty response)"))

    print(f"\n{'='*60}")
    print("✅ Done")


if __name__ == "__main__":
    main()