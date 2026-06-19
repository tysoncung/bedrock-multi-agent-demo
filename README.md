# Bedrock Multi-Agent Demo

A practical demo of multi-agent collaboration using **Amazon Bedrock Agents**. This project shows how to build a coordinated team of AI agents — a supervisor that delegates tasks to specialized workers — using Bedrock's native multi-agent collaboration feature.

## Architecture

```
┌─────────────────────────────────────────────┐
│           Supervisor Agent                  │
│         (Research Coordinator)              │
│  Instructions: Analyze → Delegate → Compile │
└────────┬────────┬────────┬─────────────────┘
         │        │        │
    ┌────▼──┐ ┌──▼────┐ ┌──▼────────┐
    │Research│ │Analysis│ │  Writer   │
    │ Agent  │ │ Agent  │ │  Agent    │
    │(Search │ │(Synthe-│ │(Format    │
    │ & Gather│ │size)   │ │ & Polish)│
    └────────┘ └────────┘ └───────────┘
         │
    ┌────▼────┐
    │Lambda FN│  ← Action group: web search / data lookups
    └─────────┘
```

### How It Works

1. **User submits a query** → Supervisor Agent receives it
2. **Supervisor decomposes** the task and routes sub-tasks to worker agents
3. **Worker agents** execute their specialty, calling Lambda action groups as needed
4. **Results flow back** to the supervisor who compiles the final response

### Collaboration Flow

```
User: "Research the latest AWS AI announcements and write a summary"

Supervisor: ──► Research Agent: "Find AWS AI announcements"
              │    └──► Lambda: Simulated web search
              │    └──► Returns findings
              │
              ├──► Analysis Agent: "Analyze trends in findings"
              │    └──► Returns insights
              │
              └──► Writer Agent: "Compose executive summary"
                   └──► Returns formatted output

Supervisor: Compiles → Final response to user
```

## Prerequisites

- [Node.js](https://nodejs.org/) 18+
- [AWS CLI](https://aws.amazon.com/cli/) configured with credentials
- [AWS CDK](https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html) CLI installed (`npm install -g aws-cdk`)
- Access to **Anthropic Claude** models in Amazon Bedrock (in your target region)
- Python 3.9+ (for Lambda functions)

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/tysoncung/bedrock-multi-agent-demo.git
cd bedrock-multi-agent-demo
npm install
```

### 2. Bootstrap & Deploy

```bash
# Bootstrap CDK (one-time per account/region)
cdk bootstrap

# Deploy the stack
cdk deploy
```

CDK will output the **Supervisor Agent ID** and **Agent Alias ID** after deployment.

### 3. Run the Demo

```bash
# Using the demo script
python3 scripts/invoke-demo.py --agent-id <AGENT_ID> --agent-alias-id <ALIAS_ID>

# Or with a custom query:
python3 scripts/invoke-demo.py \
  --agent-id <AGENT_ID> \
  --agent-alias-id <ALIAS_ID> \
  --query "Compare AWS Bedrock and SageMaker for ML deployment"
```

## Project Structure

```
bedrock-multi-agent-demo/
├── bin/
│   └── multi-agent-demo.ts          # CDK app entry point
├── lib/
│   ├── multi-agent-demo-stack.ts     # Main stack definition
│   └── agents/
│       ├── orchestrator-agent.ts     # Supervisor agent
│       ├── research-agent.ts         # Worker: research
│       ├── analysis-agent.ts         # Worker: analysis
│       └── writer-agent.ts           # Worker: writing
├── lambdas/
│   ├── web-search/
│   │   ├── index.py                  # Mock search handler
│   │   └── requirements.txt
│   └── data-format/
│       ├── index.py                  # Data formatting handler
│       └── requirements.txt
├── agent-instructions/
│   ├── orchestrator.md               # Supervisor agent prompt
│   ├── research-agent.md             # Research agent prompt
│   ├── analysis-agent.md             # Analysis agent prompt
│   └── writer-agent.md               # Writer agent prompt
├── scripts/
│   ├── setup.sh                      # One-time account setup
│   └── invoke-demo.py                # Demo invoker
├── cdk.json
├── package.json
└── tsconfig.json
```

## Agent Definitions

### Supervisor Agent (Orchestrator)
- **Role**: Understands queries, decomposes tasks, delegates to workers
- **Model**: Claude 3.5 Sonnet (or Claude 4 Sonnet if available)
- **Collaboration**: `SUPERVISOR` mode
- **Workers**: Research, Analysis, Writer

### Research Agent
- **Role**: Gathers information using action group tools
- **Model**: Claude 3 Haiku (fast, cost-effective)
- **Action Groups**: Web search Lambda, data lookup Lambda

### Analysis Agent
- **Role**: Synthesizes information, identifies patterns, draws insights
- **Model**: Claude 3.5 Sonnet
- **Action Groups**: Data format Lambda

### Writer Agent
- **Role**: Produces polished, structured output in requested format
- **Model**: Claude 3.5 Sonnet

## Customising the Demo

### Add a New Agent

1. Create instructions in `agent-instructions/<your-agent>.md`
2. Define the CDK agent construct in `lib/agents/<your-agent>.ts`
3. Wire it into `lib/multi-agent-demo-stack.ts` as a worker of the supervisor
4. Deploy: `cdk deploy`

### Modify Agent Prompts

Edit the `.md` files in `agent-instructions/` and re-deploy. Prompts are the most impactful lever — well-crafted instructions dramatically improve agent behaviour.

## Clean Up

```bash
cdk destroy
```

This removes all created AWS resources (Bedrock agents, Lambda functions, IAM roles, CloudWatch logs).

## Key Concepts

| Concept | Description |
|---------|-------------|
| **Supervisor Agent** | Orchestrator that decomposes tasks and delegates |
| **Worker Agent** | Specialized agent that handles a sub-task |
| **Collaboration Mode** | `SUPERVISOR` enables parent-child agent routing |
| **Action Group** | Lambda functions that agents can invoke as tools |
| **Agent Instructions** | System prompts that define agent behavior and constraints |

## Pricing Considerations

- **Bedrock Agents**: Charged per model invocation + per agent invocation
- **Lambda**: Charged per request + compute duration
- **Considerations**: Use smaller models (Haiku) for simple workers; reserve larger models (Sonnet) for supervisor and complex reasoning

## References

- [Amazon Bedrock Agents Documentation](https://docs.aws.amazon.com/bedrock/latest/userguide/agents.html)
- [Multi-agent Collaboration](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-multi-agent.html)
- [AWS CDK Bedrock Agents L1 Construct](https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_bedrock-readme.html)