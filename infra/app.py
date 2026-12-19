#!/usr/bin/env python3
import os

import aws_cdk as cdk

from hirelens_infra.stack import HireLensStack

app = cdk.App()
region = app.node.try_get_context("region") or "ap-south-1"
env_name = app.node.try_get_context("envName") or "prod"
HireLensStack(
    app,
    f"HireLens-{env_name}",
    env=cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region=region),
    description="HireLens Phase 1: web app, API, worker, PostgreSQL and file storage",
)
app.synth()
