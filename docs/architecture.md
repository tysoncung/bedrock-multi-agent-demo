# Architecture Deep Dive

## Sequence Diagram

Below is a Mermaid sequence diagram showing the full invocation flow. GitHub renders this natively.

```mermaid
sequenceDiagram
    participant User
    participant Supervisor as Supervisor Agent<br/>(Claude Sonnet)
    participant Runtime as Bedrock Runtime<br/>(Orchestration Layer)
    participant Research as Research Agent<br/>(Claude Haiku)
    participant Analysis as Analysis Agent<br/>(Claude Sonnet)
    participant Writer as Writer Agent<br/>(Claude Sonnet)
    participant Lambda as Lambda Action Groups<br/>(Python 3.12)

    User->>Supervisor: Query: "Research AWS AI announcements and write a summary"

    Note over Supervisor: Step 1: Understand & Decompose
    Supervisor->>Runtime: Delegation signal → research-agent
    Runtime->>Research: Fresh invocation with delegation context
    Research->>Lambda: web_search(query="AWS AI announcements")
    Lambda-->>Research: Structured findings (mock KB)
    Research-->>Runtime: Research findings
    Runtime-->>Supervisor: Research findings passed to context

    Note over Supervisor: Step 2: Analysis
    Supervisor->>Runtime: Delegation signal → analysis-agent
    Runtime->>Analysis: Fresh invocation with research findings
    Analysis->>Lambda: format_data(content=findings, style="table")
    Lambda-->>Analysis: Formatted analysis
    Analysis-->>Runtime: Synthesised insights
    Runtime-->>Supervisor: Analysis added to context

    Note over Supervisor: Step 3: Writing
    Supervisor->>Runtime: Delegation signal → writer-agent
    Runtime->>Writer: Fresh invocation with analysis
    Writer-->>Runtime: Polished executive summary
    Runtime-->>Supervisor: Final draft

    Note over Supervisor: Step 4: Compile
    Supervisor-->>User: Complete response
```

## Runtime Architecture

### Key Components

```
┌────────────────────────────────────────────────────────────┐
│                   AWS Account                               │
│                                                            │
│   ┌────────────────────┐    ┌──────────────────────────┐   │
│   │  Bedrock Service    │    │  Bedrock Agent Runtime   │   │
│   │  (Model Access)     │    │  (Orchestration Engine)  │   │
│   │  ┌──────────────┐   │    │                          │   │
│   │  │ Claude Haiku │   │    │  • Manages agent state   │   │
│   │  │ Claude Sonnet│   │    │  • Routes delegations    │   │
│   │  └──────────────┘   │    │  • Handles timeouts      │   │
│   └────────────────────┘    │  • Collects traces        │   │
│                              └──────────────────────────┘   │
│                                                            │
│   ┌──────────────────────────────────────────────┐         │
│   │           IAM Role (shared)                   │         │
│   │  • bedrock:InvokeModel                        │         │
│   │  • lambda:InvokeFunction                      │         │
│   └──────────────────────────────────────────────┘         │
│                                                            │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│   │ Research Ag. │  │ Analysis Ag. │  │  Writer Ag.  │    │
│   │ (CfnAgent)   │  │ (CfnAgent)   │  │  (CfnAgent)  │    │
│   └──────┬───────┘  └──────┬───────┘  └──────────────┘    │
│          │                 │                               │
│   ┌──────▼─────────────────▼──────────────────────────┐   │
│   │            Lambda Functions                         │   │
│   │  WebSearchLambda  │  DataFormatLambda               │   │
│   └───────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────┘
```

## Agent-Creation Dependency Order

There is a subtle deployment constraint: worker agents must be created **before** the supervisor that references them, because the supervisor's `agentCollaborators` list requires the workers' alias ARNs.

In CDK this is handled automatically via reference chaining:

```
ResearchAgent (CfnAgent) ──ref──► ResearchAgent ARN
AnalysisAgent (CfnAgent) ──ref──► AnalysisAgent ARN
WriterAgent (CfnAgent)    ──ref──► WriterAgent ARN
       │
       ▼
OrchestratorAgent (CfnAgent) ──references──► all 3 worker alias ARNs
       │
       ▼
OrchestratorAlias (CfnAgentAlias) ──ref──► OrchestratorAgent ID
```

CDK synthesises this into CloudFormation `DependsOn` clauses automatically.

## IAM Policy Breakdown

```
BedrockAgentExecutionRole
├── Trust: bedrock.amazonaws.com
│
├── Allow: bedrock:InvokeModel, bedrock:InvokeModelWithResponseStream
│   └── Resource: * (all foundation models in account)
│
├── Allow: lambda:InvokeFunction
│   └── Resource: arn:aws:lambda:*:*:function:WebSearchLambda*
│
└── Allow: lambda:InvokeFunction
    └── Resource: arn:aws:lambda:*:*:function:DataFormatLambda*
```

No Lambda resource policy is needed — the invoke permission is granted via the execution role, and Lambda trusts the Bedrock service principal by default when invoked through the agent runtime.