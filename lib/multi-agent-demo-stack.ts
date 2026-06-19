import * as cdk from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as bedrock from 'aws-cdk-lib/aws-bedrock';
import { Construct } from 'constructs';
import * as path from 'path';
import * as fs from 'fs';

export class MultiAgentDemoStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const stack = cdk.Stack.of(this);

    // ── Lambda: Web Search Action Group ──
    const webSearchLambda = new lambda.Function(this, 'WebSearchLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'index.lambda_handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', 'lambdas', 'web-search')),
      timeout: cdk.Duration.seconds(30),
      memorySize: 256,
      description: 'Bedrock Agent action group: web search and data lookup',
    });

    // ── Lambda: Data Format Action Group ──
    const dataFormatLambda = new lambda.Function(this, 'DataFormatLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'index.lambda_handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', 'lambdas', 'data-format')),
      timeout: cdk.Duration.seconds(30),
      memorySize: 256,
      description: 'Bedrock Agent action group: data formatting and transformation',
    });

    // ── IAM: Bedrock Agent Execution Role ──
    const agentRole = new iam.Role(this, 'BedrockAgentExecutionRole', {
      assumedBy: new iam.ServicePrincipal('bedrock.amazonaws.com'),
      description: 'Execution role for Bedrock Agents multi-agent demo',
    });

    webSearchLambda.grantInvoke(agentRole);
    dataFormatLambda.grantInvoke(agentRole);

    agentRole.addToPolicy(new iam.PolicyStatement({
      actions: ['bedrock:InvokeModel', 'bedrock:InvokeModelWithResponseStream'],
      resources: ['*'],
    }));

    // ── Action Group Schemas ──
    const searchFunctionSchema: bedrock.CfnAgent.FunctionSchemaProperty = {
      functions: [
        {
          name: 'web_search',
          description: 'Search the web or knowledge base for information on a given topic',
          parameters: {
            query: { type: 'string', description: 'The search query', required: true },
          },
        },
        {
          name: 'data_lookup',
          description: 'Query structured data sources for specific facts or figures',
          parameters: {
            topic: { type: 'string', description: 'The topic to look up', required: true },
          },
        },
      ],
    };

    const formatFunctionSchema: bedrock.CfnAgent.FunctionSchemaProperty = {
      functions: [
        {
          name: 'format_data',
          description: 'Format data as a table or bullet list',
          parameters: {
            content: { type: 'string', description: 'The data content to format', required: true },
            format_style: { type: 'string', description: 'Output format: table, bullets, or text', required: false },
          },
        },
      ],
    };

    // ── Lambda executor helper ──
    const lambdaExecutor = (fn: lambda.Function): bedrock.CfnAgent.ActionGroupExecutorProperty => ({
      lambda: fn.functionArn,
    });

    // ── Agent: Research (Worker) ──
    const researchAgent = new bedrock.CfnAgent(this, 'ResearchAgent', {
      agentName: 'research-agent',
      agentResourceRoleArn: agentRole.roleArn,
      description: 'Research specialist — gathers information using action group tools',
      instruction: readInstructions('research-agent'),
      foundationModel: 'anthropic.claude-3-haiku-20240307-v1:0',
      autoPrepare: true,
      skipResourceInUseCheckOnDelete: true,
      actionGroups: [{
        actionGroupName: 'web-search-actions',
        description: 'Web search and data lookup tools',
        actionGroupExecutor: lambdaExecutor(webSearchLambda),
        actionGroupState: 'ENABLED',
        functionSchema: searchFunctionSchema,
      }],
    });

    // ── Agent: Analysis (Worker) ──
    const analysisAgent = new bedrock.CfnAgent(this, 'AnalysisAgent', {
      agentName: 'analysis-agent',
      agentResourceRoleArn: agentRole.roleArn,
      description: 'Analysis specialist — synthesises information and draws insights',
      instruction: readInstructions('analysis-agent'),
      foundationModel: 'anthropic.claude-3-5-sonnet-20241022-v2:0',
      autoPrepare: true,
      skipResourceInUseCheckOnDelete: true,
      actionGroups: [{
        actionGroupName: 'data-format-actions',
        description: 'Data formatting tools',
        actionGroupExecutor: lambdaExecutor(dataFormatLambda),
        actionGroupState: 'ENABLED',
        functionSchema: formatFunctionSchema,
      }],
    });

    // ── Agent: Writer (Worker) ──
    const writerAgent = new bedrock.CfnAgent(this, 'WriterAgent', {
      agentName: 'writer-agent',
      agentResourceRoleArn: agentRole.roleArn,
      description: 'Writing specialist — produces polished, structured content',
      instruction: readInstructions('writer-agent'),
      foundationModel: 'anthropic.claude-3-5-sonnet-20241022-v2:0',
      autoPrepare: true,
      skipResourceInUseCheckOnDelete: true,
    });

    // ── Agent IDs (resolve at deploy time) ──
    const researchAgentId = researchAgent.ref;
    const analysisAgentId = analysisAgent.ref;
    const writerAgentId = writerAgent.ref;

    // ── Build collaborator entries for supervisor ──
    const collaboratorArn = (agentId: string): string =>
      `arn:aws:bedrock:${stack.region}:${stack.account}:agent/${agentId}/TSTALIASID`;

    const agentCollaborators: bedrock.CfnAgent.AgentCollaboratorProperty[] = [
      {
        collaboratorName: 'research-agent',
        agentDescriptor: { aliasArn: collaboratorArn(researchAgentId) },
        collaborationInstruction:
          'Delegate research and information gathering tasks. Has web search and data lookup tools. Returns structured findings.',
      },
      {
        collaboratorName: 'analysis-agent',
        agentDescriptor: { aliasArn: collaboratorArn(analysisAgentId) },
        collaborationInstruction:
          'Delegate analysis and synthesis tasks. Provide research findings. Returns structured insights and patterns.',
      },
      {
        collaboratorName: 'writer-agent',
        agentDescriptor: { aliasArn: collaboratorArn(writerAgentId) },
        collaborationInstruction:
          'Delegate writing and formatting tasks. Provide analysed content. Returns polished output in the requested format.',
      },
    ];

    // ── Agent: Orchestrator (Supervisor) ──
    const orchestratorAgent = new bedrock.CfnAgent(this, 'OrchestratorAgent', {
      agentName: 'research-coordinator',
      agentResourceRoleArn: agentRole.roleArn,
      description: 'Supervisor agent that orchestrates research, analysis, and writing',
      instruction: readInstructions('orchestrator'),
      foundationModel: 'anthropic.claude-3-5-sonnet-20241022-v2:0',
      autoPrepare: true,
      skipResourceInUseCheckOnDelete: true,
      agentCollaboration: 'SUPERVISOR',
      agentCollaborators,
    });

    // ── Supervisor Agent Alias ──
    const orchestratorAlias = new bedrock.CfnAgentAlias(this, 'OrchestratorAlias', {
      agentAliasName: 'v1',
      agentId: orchestratorAgent.ref,
      description: 'Production alias for the research coordinator',
    });

    // Helper: read agent instruction files
    function readInstructions(agentName: string): string {
      return fs.readFileSync(
        path.join(__dirname, '..', 'agent-instructions', `${agentName}.md`),
        'utf-8',
      );
    }

    // ── Outputs ──
    new cdk.CfnOutput(this, 'SupervisorAgentId', {
      value: orchestratorAgent.ref,
      description: 'Supervisor Agent ID — use for invoking the multi-agent system',
    });

    new cdk.CfnOutput(this, 'SupervisorAgentAliasId', {
      value: orchestratorAlias.ref,
      description: 'Supervisor Agent Alias ID',
    });

    new cdk.CfnOutput(this, 'Region', {
      value: stack.region,
      description: 'Deployed region',
    });
  }
}