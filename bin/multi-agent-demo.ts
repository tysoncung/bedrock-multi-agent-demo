#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { MultiAgentDemoStack } from '../lib/multi-agent-demo-stack';

const app = new cdk.App();
new MultiAgentDemoStack(app, 'BedrockMultiAgentDemo', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'Multi-agent collaboration demo using Amazon Bedrock Agents',
});