"""HireLens on AWS.

    Browser -> CloudFront --/*------> S3 (web app)
                          \\-/api/*--> Application Load Balancer -> API (ECS Fargate)
    API and worker (ECS Fargate) -> RDS PostgreSQL, S3 (resumes), Bedrock (AI), SES (email)

Costs are kept low for launch: no NAT gateway (tasks run in public subnets
with security groups), a small Graviton database, one API and one worker task.
"""
import os

import aws_cdk as cdk
from aws_cdk import (
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_ec2 as ec2,
    aws_ecs as ecs,
    aws_ecs_patterns as ecs_patterns,
    aws_iam as iam,
    aws_logs as logs,
    aws_rds as rds,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_secretsmanager as secretsmanager,
)
from constructs import Construct

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

SPA_REWRITE = """
function handler(event) {
  var req = event.request;
  var uri = req.uri;
  if (uri.indexOf('/api/') === 0) { return req; }
  if (uri.indexOf('.') === -1) { req.uri = '/index.html'; }
  return req;
}
"""


class HireLensStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        ctx = self.node.try_get_context
        env_name = ctx("envName") or "prod"
        is_prod = env_name == "prod"
        app_url = ctx("appUrl") or ""
        email_from = ctx("emailFrom") or ""
        require_verify = str(ctx("requireEmailVerification") or "false").lower()
        model_id = ctx("bedrockModelId") or "anthropic.claude-opus-5-5"
        bedrock_region = ctx("bedrockRegion") or ""
        retain = cdk.RemovalPolicy.RETAIN if is_prod else cdk.RemovalPolicy.DESTROY

        # ---------- network ----------
        vpc = ec2.Vpc(
            self, "Vpc", max_azs=2, nat_gateways=0,
            subnet_configuration=[
                ec2.SubnetConfiguration(name="public", subnet_type=ec2.SubnetType.PUBLIC, cidr_mask=24),
                ec2.SubnetConfiguration(name="db", subnet_type=ec2.SubnetType.PRIVATE_ISOLATED, cidr_mask=24),
            ],
        )

        # ---------- database ----------
        db_sg = ec2.SecurityGroup(self, "DbSg", vpc=vpc, description="PostgreSQL")
        db = rds.DatabaseInstance(
            self, "Db",
            engine=rds.DatabaseInstanceEngine.postgres(version=rds.PostgresEngineVersion.VER_16),
            instance_type=ec2.InstanceType.of(ec2.InstanceClass.BURSTABLE4_GRAVITON, ec2.InstanceSize.MICRO),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_ISOLATED),
            security_groups=[db_sg],
            credentials=rds.Credentials.from_generated_secret("hirelens"),
            database_name="hirelens",
            allocated_storage=20,
            max_allocated_storage=100,
            storage_encrypted=True,
            backup_retention=cdk.Duration.days(7),
            deletion_protection=is_prod,
            removal_policy=cdk.RemovalPolicy.SNAPSHOT if is_prod else cdk.RemovalPolicy.DESTROY,
            publicly_accessible=False,
        )

        # ---------- storage ----------
        resumes = s3.Bucket(
            self, "Resumes",
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            versioned=False,
            removal_policy=retain,
            auto_delete_objects=not is_prod,
        )

        app_secret = secretsmanager.Secret(
            self, "AppSecret",
            description="HireLens token signing key",
            generate_secret_string=secretsmanager.SecretStringGenerator(password_length=64, exclude_punctuation=True),
        )

        # ---------- containers ----------
        cluster = ecs.Cluster(self, "Cluster", vpc=vpc, container_insights_v2=ecs.ContainerInsights.ENABLED)
        image = ecs.ContainerImage.from_asset(os.path.join(ROOT, "backend"),
                                              platform=cdk.aws_ecr_assets.Platform.LINUX_ARM64)

        environment = {
            "HIRELENS_ENV": "prod",
            "HIRELENS_DB_HOST": db.db_instance_endpoint_address,
            "HIRELENS_DB_PORT": db.db_instance_endpoint_port,
            "HIRELENS_DB_NAME": "hirelens",
            "HIRELENS_STORAGE_BACKEND": "s3",
            "HIRELENS_S3_BUCKET": resumes.bucket_name,
            "HIRELENS_AWS_REGION": self.region,
            "HIRELENS_AI_PROVIDER": "bedrock",
            "HIRELENS_BEDROCK_MODEL_ID": model_id,
            "HIRELENS_BEDROCK_REGION": bedrock_region,
            "HIRELENS_EMAIL_BACKEND": "ses" if email_from else "console",
            "HIRELENS_EMAIL_FROM": email_from or "HireLens <no-reply@example.com>",
            "HIRELENS_PUBLIC_APP_URL": app_url,
            "HIRELENS_CORS_ORIGINS": "",  # same origin through CloudFront
            "HIRELENS_REQUIRE_EMAIL_VERIFICATION": require_verify,
            "HIRELENS_RUN_WORKER_IN_PROCESS": "false",
        }
        secrets = {
            "HIRELENS_DB_USER": ecs.Secret.from_secrets_manager(db.secret, "username"),
            "HIRELENS_DB_PASSWORD": ecs.Secret.from_secrets_manager(db.secret, "password"),
            "HIRELENS_SECRET_KEY": ecs.Secret.from_secrets_manager(app_secret),
        }
        runtime = ecs.RuntimePlatform(cpu_architecture=ecs.CpuArchitecture.ARM64,
                                      operating_system_family=ecs.OperatingSystemFamily.LINUX)

        api = ecs_patterns.ApplicationLoadBalancedFargateService(
            self, "Api",
            cluster=cluster,
            cpu=512,
            memory_limit_mib=1024,
            desired_count=1,
            public_load_balancer=True,
            assign_public_ip=True,
            task_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            runtime_platform=runtime,
            circuit_breaker=ecs.DeploymentCircuitBreaker(rollback=True),
            task_image_options=ecs_patterns.ApplicationLoadBalancedTaskImageOptions(
                image=image,
                container_port=8000,
                environment=environment,
                secrets=secrets,
                log_driver=ecs.LogDrivers.aws_logs(stream_prefix="api", log_retention=logs.RetentionDays.ONE_MONTH),
            ),
        )
        api.target_group.configure_health_check(path="/api/health", healthy_http_codes="200")
        api.service.auto_scale_task_count(min_capacity=1, max_capacity=4).scale_on_cpu_utilization(
            "Cpu", target_utilization_percent=60)

        worker_task = ecs.FargateTaskDefinition(self, "WorkerTask", cpu=512, memory_limit_mib=1024,
                                                runtime_platform=runtime)
        worker_task.add_container(
            "worker",
            image=image,
            command=["python", "-m", "app.worker"],
            environment=environment,
            secrets=secrets,
            logging=ecs.LogDrivers.aws_logs(stream_prefix="worker", log_retention=logs.RetentionDays.ONE_MONTH),
        )
        worker = ecs.FargateService(
            self, "Worker", cluster=cluster, task_definition=worker_task, desired_count=1,
            assign_public_ip=True, vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            circuit_breaker=ecs.DeploymentCircuitBreaker(rollback=True),
        )
        worker.auto_scale_task_count(min_capacity=1, max_capacity=4).scale_on_cpu_utilization(
            "Cpu", target_utilization_percent=60)

        for svc in (api.service, worker):
            db.connections.allow_default_port_from(svc, "App to PostgreSQL")
            role = svc.task_definition.task_role
            resumes.grant_read_write(role)
            resumes.grant_delete(role)
            # Claude (Bedrock Mantle endpoint) and Titan embeddings. If AI calls fail with
            # AccessDenied, check the action names in the Bedrock docs for your region.
            role.add_to_principal_policy(iam.PolicyStatement(
                actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream", "bedrock-mantle:*"],
                resources=["*"],
            ))
            if email_from:
                role.add_to_principal_policy(iam.PolicyStatement(actions=["ses:SendEmail", "ses:SendRawEmail"],
                                                                 resources=["*"]))

        # ---------- web app + CDN ----------
        site = s3.Bucket(
            self, "Site",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
        spa_fn = cloudfront.Function(self, "SpaRewrite", code=cloudfront.FunctionCode.from_inline(SPA_REWRITE),
                                     runtime=cloudfront.FunctionRuntime.JS_2_0)
        dist = cloudfront.Distribution(
            self, "Cdn",
            default_root_object="index.html",
            price_class=cloudfront.PriceClass.PRICE_CLASS_200,
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(site),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                response_headers_policy=cloudfront.ResponseHeadersPolicy.SECURITY_HEADERS,
                function_associations=[cloudfront.FunctionAssociation(
                    function=spa_fn, event_type=cloudfront.FunctionEventType.VIEWER_REQUEST)],
            ),
            additional_behaviors={
                "/api/*": cloudfront.BehaviorOptions(
                    origin=origins.LoadBalancerV2Origin(
                        api.load_balancer, protocol_policy=cloudfront.OriginProtocolPolicy.HTTP_ONLY,
                        read_timeout=cdk.Duration.seconds(60)),
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                ),
            },
        )

        dist_dir = os.path.join(ROOT, "frontend", "dist")
        if os.path.isdir(dist_dir):
            s3deploy.BucketDeployment(
                self, "DeploySite",
                sources=[s3deploy.Source.asset(dist_dir)],
                destination_bucket=site,
                distribution=dist,
                distribution_paths=["/*"],
            )

        cdk.CfnOutput(self, "AppUrl", value=f"https://{dist.distribution_domain_name}",
                      description="Open HireLens here")
        cdk.CfnOutput(self, "ResumeBucket", value=resumes.bucket_name)
        cdk.CfnOutput(self, "DatabaseSecret", value=db.secret.secret_name)
