# Bedrock Multi-Agent Demo

A practical demo of multi-agent collaboration using **Amazon Bedrock Agents**. This project shows how to build a coordinated team of AI agents — a supervisor that delegates tasks to specialized workers — using Bedrock's native multi-agent collaboration feature.

---

## Architecture

```
┌──────────────────────────────────────────────────┐
│                  User / Client                    │
└──────────────────────┬───────────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────────┐
│              Supervisor Agent                     │
│            (Research Coordinator)                 │
│  Model: Claude 3.5 Sonnet                        │
│  Mode:  SUPERVISOR                                │
│  ┌──────────────────────────────────────────┐    │
│  │ 1. Understand & decompose the query      │    │
│  │ 2. Delegate sub-tasks to workers         │    │
│  │ 3. Compile results → final response      │    │
│  └──────────────────────────────────────────┘    │
└────────┬──────────────┬──────────────┬───────────┘
         │ delegate      │ delegate     │ delegate
         ▼               ▼              ▼
┌────────────────┐ ┌─────────────┐ ┌──────────────┐
│ Research Agent │ │Analysis Ag. │ │ Writer Agent │
│ Claude Haiku   │ │Claude Sonnet│ │Claude Sonnet │
│                │ │             │ │              │
│ web_search()   │ │format_data()│ │(no tools)    │
│ data_lookup()  │ │             │ │              │
└───────┬────────┘ └─────────────┘ └──────────────┘
        │
        ▼
┌────────────────┐
│ Lambda Handler │  ← Action group: Python 3.12
│ (Mock KB)      │     Invoked by Bedrock runtime
└────────────────┘
```

---

## How Inter-Agent Communication Works

This is the most commonly misunderstood part of Bedrock multi-agent — let's be precise.

### The Delegation Flow

**The supervisor does NOT call workers directly.** When the supervisor decides to delegate, it signals Bedrock's managed orchestration layer:

```
1. Supervisor model emits:  "I need to delegate to research-agent"
2. Bedrock runtime intercepts this signal
3. Runtime starts a FRESH invocation of the research agent with its own:
   - Model (Claude Haiku)
   - Instructions (research-agent.md)
   - Action groups (web-search Lambda)
4. Research agent runs independently, calls its Lambda tools if needed
5. Research agent's final response is returned to the supervisor's context window
6. Supervisor continues reasoning with the worker's output
7. Repeats for analysis-agent, writer-agent as needed
8. Supervisor produces the final compiled response
```

### Key Implications

| Aspect | Detail |
|--------|--------|
| **Each worker is stateless** | Every delegation is a fresh invocation — workers don't persist state between calls |
| **Context passing** | The supervisor's delegation instruction IS the context. It tells the worker what to do and includes relevant data in the instruction text |
| **No shared memory** | Workers don't share a vector store or memory bank unless you build one as an action group tool |
| **Orchestration is managed** | No custom routing code — Bedrock's runtime handles queuing, timeouts, and error propagation |
| **Determinism** | Because the orchestration is model-driven (not code-driven), results can vary between invocations. Well-crafted supervisor instructions improve consistency |

### Sequence Diagram

```
User           Supervisor         Bedrock Runtime      Research Agent     Lambda
 │                  │                    │                   │              │
 │── query ────────►│                    │                   │              │
 │                  │                    │                   │              │
 │                  │── decompose ──────►│                   │              │
 │                  │◄─ "delegate to     │                   │              │
 │                  │    research" ──────┤                   │              │
 │                  │                    │── invoke ────────►│              │
 │                  │                    │                   │── search() ─►│
 │                  │                    │                   │◄─ results ───┤
 │                  │                    │                   │              │
 │                  │                    │◄─ findings ───────┤              │
 │                  │◄─ findings ────────┤                   │              │
 │                  │                    │                   │              │
 │                  │── delegate to ────►│                   │              │
 │                  │    analysis        │── invoke ────────►│              │
 │                  │                    │                   │              │
 │                  │◄─ insights ────────┤◄─ insights ──────┤              │
 │                  │                    │                   │              │
 │                  │── delegate to ────►│                   │              │
 │                  │    writer          │── invoke ────────►│              │
 │                  │                    │                   │              │
 │                  │◄─ draft ───────────┤◄─ draft ─────────┤              │
 │                  │                    │                   │              │
 │◄─ final response─┤                    │                   │              │
```

---

## Authentication & Security Model

### No Per-Agent Auth

Workers do not authenticate to each other, and there is no API key or JWT between agents. Authentication is handled entirely by **AWS IAM at the service level**.

### The IAM Role

A single **Bedrock Agent Execution Role** (`BedrockAgentExecutionRole`) is shared by all agents in the stack:

```json
{
  "Effect": "Allow",
  "Action": [
    "bedrock:InvokeModel",
    "bedrock:InvokeModelWithResponseStream"
  ],
  "Resource": "*"   // Scope to specific model ARNs in production
}
```

Plus Lambda invoke permissions for each action group:
```json
{
  "Effect": "Allow",
  "Action": "lambda:InvokeFunction",
  "Resource": "arn:aws:lambda:...:function:WebSearchLambda*"
}
```

### How Agent Binding Works

Worker agents are linked to the supervisor via **alias ARNs specified at deploy time** in the CloudFormation template:

```typescript
const agentCollaborators = [
  {
    collaboratorName: 'research-agent',
    agentDescriptor: {
      aliasArn: 'arn:aws:bedrock:us-west-2:123456789012:agent/ABC123/TSTALIASID',
    },
    collaborationInstruction: 'Delegate research and information gathering tasks...',
  },
];
```

This means:
- **Deploy-time binding** — the collaborator list is configured in `CfnAgent` properties, not discovered at runtime
- **Alias-based** — workers are referenced by their alias ARN (auto-created `TSTALIASID` for test, or custom aliases)
- **Single account/region** — all agents must be in the same AWS account and region
- **No runtime auth handshake** — Bedrock's internal service context handles routing between agents

### Security Boundaries

| Boundary | Mechanism |
|----------|-----------|
| Agent → Agent | None (managed orchestration within Bedrock) |
| Agent → Lambda | IAM role (Lambda resource policy + execution role) |
| Agent → Model | IAM role (InvokeModel permission) |
| User → Agent | IAM + Bedrock runtime API auth (SigV4 / AWS credentials) |
| Cross-account | Not supported for multi-agent collaboration |

### Best Practices for Production

- **Scope IAM policies** to specific model ARNs and Lambda ARNs rather than using `"Resource": "*"`
- **Use Bedrock Guardrails** to constrain agent outputs and prevent prompt injection
- **Enable CloudTrail** for audit logging of all agent invocations
- **Use custom agent aliases** (not `TSTALIASID`) for deployment environments (dev/staging/prod)

---

## Comparison: Bedrock Multi-Agent vs. Custom Frameworks

| Aspect | Bedrock Multi-Agent | Custom (LangGraph, CrewAI, AutoGen) |
|--------|--------------------|--------------------------------------|
| **Communication** | Managed orchestration layer — Bedrock runtime routes calls | Direct function calls, message bus, or RPC |
| **Auth** | Shared IAM role | JWT, API keys, mTLS, service meshes |
| **State** | Via supervisor context (text passing) | Shared memory, vector store, DB |
| **Latency** | Higher (service hops + model invocations per hop) | Lower (in-process, fewer network hops) |
| **Observability** | CloudWatch + Bedrock trace events | Custom logging, LangSmith, Arize |
| **Determinism** | Model-dependent — orchestration is a model decision | Code-defined — fully deterministic routing |
| **Model per agent** | Yes — each agent can use a different foundation model | Yes — any LLM provider |
| **Deploy** | CloudFormation / CDK | Python package, Docker, Kubernetes |

**When to use this demo's approach:**
- You want AWS-managed infrastructure with minimal ops
- Your agents need different models (Haiku for cheap workers, Sonnet for reasoning)
- You're already in AWS and want native IAM integration
- You don't need custom routing logic or shared memory

**When to use a custom framework:**
- You need peer-to-peer agent communication (not just supervisor/worker)
- You need shared state or memory across agents
- You need fully deterministic orchestration logic
- You're running outside AWS or need multi-cloud agents

---

## Prerequisites

- [Node.js](https://nodejs.org/) 18+
- [AWS CLI](https://aws.amazon.com/cli/) configured with credentials
- [AWS CDK](https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html) CLI installed (`npm install -g aws-cdk`)
- Access to **Anthropic models** in Amazon Bedrock (in your target region)
- Python 3.9+ (for Lambda functions)

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/tysoncung/bedrock-multi-agent-demo.git
cd bedrock-multi-agent-demo
npm install
```

### 2. Request Bedrock Model Access

In the AWS Console, navigate to **Amazon Bedrock → Model access** and request access for:
- `anthropic.claude-3-haiku-20240307-v1:0`
- `anthropic.claude-3-5-sonnet-20241022-v2:0`

### 3. Bootstrap & Deploy

```bash
# Bootstrap CDK (one-time per account/region)
cdk bootstrap

# Deploy the stack
cdk deploy
```

CDK will output the **Supervisor Agent ID** and **Supervisor Agent Alias ID** after deployment.

### 4. Run the Demo

```bash
# Interactive mode
python3 scripts/invoke-demo.py --agent-id <AGENT_ID> --agent-alias-id <ALIAS_ID>

# Or with a custom query
python3 scripts/invoke-demo.py \
  --agent-id <AGENT_ID> \
  --agent-alias-id <ALIAS_ID> \
  --query "Compare AWS Bedrock and SageMaker for ML deployment"
```

---

## Project Structure

```
bedrock-multi-agent-demo/
├── bin/
│   └── multi-agent-demo.ts           # CDK app entry point
├── lib/
│   └── multi-agent-demo-stack.ts     # Main stack — all agents, roles, Lambdas
├── lambdas/
│   ├── web-search/
│   │   ├── index.py                  # Mock search & data lookup handler
│   │   └── requirements.txt
│   └── data-format/
│       ├── index.py                  # Data formatting handler
│       └── requirements.txt
├── agent-instructions/
│   ├── orchestrator.md               # Supervisor system prompt
│   ├── research-agent.md             # Research worker prompt
│   ├── analysis-agent.md             # Analysis worker prompt
│   └── writer-agent.md               # Writer worker prompt
├── scripts/
│   └── invoke-demo.py                # CLI invoker with sample queries
├── cdk.json
├── package.json
└── tsconfig.json
```

---

## Agent Definitions

### Supervisor Agent (Orchestrator)
| Property | Value |
|----------|-------|
| **Role** | Understands queries, decomposes tasks, delegates to workers |
| **Model** | Claude 3.5 Sonnet |
| **Collaboration** | `SUPERVISOR` mode |
| **Workers** | Research, Analysis, Writer |

### Research Agent
| Property | Value |
|----------|-------|
| **Role** | Gathers information using action group tools |
| **Model** | Claude 3 Haiku (fast, cost-effective) |
| **Action Groups** | `web_search()`, `data_lookup()` — backed by Lambda |

### Analysis Agent
| Property | Value |
|----------|-------|
| **Role** | Synthesises information, identifies patterns, draws insights |
| **Model** | Claude 3.5 Sonnet |
| **Action Groups** | `format_data()` — table/bullet formatting via Lambda |

### Writer Agent
| Property | Value |
|----------|-------|
| **Role** | Produces polished, structured output in requested format |
| **Model** | Claude 3.5 Sonnet |
| **Action Groups** | None (pure text generation) |

---

## Customising the Demo

### Add a New Agent

1. Create instructions in `agent-instructions/<your-agent>.md`
2. Define the CDK agent construct in `lib/multi-agent-demo-stack.ts` (add a `CfnAgent`)
3. Add it to the supervisor's `agentCollaborators` array
4. Deploy: `cdk deploy`

### Modify Agent Prompts

Edit the `.md` files in `agent-instructions/` and re-deploy. Prompts are the most impactful lever — well-crafted instructions dramatically improve agent behaviour.

---

## Clean Up

```bash
cdk destroy
```

This removes all created AWS resources (Bedrock agents, Lambda functions, IAM roles, CloudWatch logs).

---

## Pricing Considerations

- **Bedrock Agents**: Charged per model invocation + per agent invocation
- **Lambda**: Charged per request + compute duration
- **Multi-agent amplification**: Each delegation to a worker agent incurs a full model invocation for that worker. A query that hits all 3 workers effectively runs 4 model calls (1 supervisor + 3 workers)
- **Optimisation**: Use Haiku for simple worker tasks; reserve Sonnet for supervisor and complex reasoning

---

## References

- [Amazon Bedrock Agents Documentation](https://docs.aws.amazon.com/bedrock/latest/userguide/agents.html)
- [Multi-agent Collaboration](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-multi-agent.html)
- [AWS CDK Bedrock Agents L1 Construct](https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_bedrock-readme.html)

---

## Further Reading

| Document | Covers |
|----------|--------|
| [`docs/architecture.md`](docs/architecture.md) | Mermaid sequence diagrams, deployment dependency order, IAM policy breakdown |
| [`docs/ecs-auth-patterns.md`](docs/ecs-auth-patterns.md) | Why ECS, bridge pattern (Lambda → ECS), m2m auth (IAM SigV4, JWT, mTLS, SQS async) |
| [`lambdas/compute-bridge/`](lambdas/compute-bridge/) | Starter Lambda bridge with JWT token exchange for forwarding tasks to ECS |