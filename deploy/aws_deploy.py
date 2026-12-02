"""Deploy (or update) the web app on AWS: CloudFront -> EC2 (Docker: app + Neo4j), Bedrock via instance role.

    python deploy/aws_deploy.py                 # create or update the stack, then print the public URL
    python deploy/aws_deploy.py --status        # show URL / health only
    python deploy/aws_teardown.py               # delete everything this script created

Uses the AWS credentials from .env / the default chain (needs permissions for CloudFormation, EC2, IAM,
S3, SSM, CloudFront). Everything is tagged Project=migration-planner. Nothing is pushed to git.
State (URL, access code) is written to deploy/.deploy-state.json, which is gitignored.
"""

import argparse
import io
import json
import secrets
import sys
import tarfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import p1.config  # noqa: E402,F401  (loads .env)
import boto3  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402

STACK = "migration-planner"
PREFIX = "/migration-planner"
STATE = Path(__file__).resolve().parent / ".deploy-state.json"
TAGS = [{"Key": "Project", "Value": "migration-planner"}]
BUNDLE_PATHS = ["Dockerfile", "requirements-web.txt", "run_p1.py", "p1", "web", "data"]
AMI_PARAM = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
# Claude models need Anthropic's one-time use-case form in this account; hide them until it is submitted.
DEFAULT_BLOCKED = "bedrock:us.anthropic.claude-haiku-4-5-20251001-v1:0,bedrock:us.anthropic.claude-sonnet-4-6"


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def make_bundle() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in BUNDLE_PATHS:
            tar.add(ROOT / rel, arcname=rel,
                    filter=lambda ti: None if "__pycache__" in ti.name or ti.name.endswith(".pyc") else ti)
    return buf.getvalue()


def ensure_bucket(s3, name: str, region: str) -> None:
    try:
        s3.head_bucket(Bucket=name)
        return
    except ClientError:
        pass
    log(f"creating artifacts bucket {name}")
    kw = {} if region == "us-east-1" else {"CreateBucketConfiguration": {"LocationConstraint": region}}
    s3.create_bucket(Bucket=name, **kw)
    s3.put_public_access_block(Bucket=name, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    s3.put_bucket_tagging(Bucket=name, Tagging={"TagSet": TAGS})


def ensure_params(ssm, model: str, blocked: str, access_code: str | None) -> dict:
    def get(name):
        try:
            return ssm.get_parameter(Name=f"{PREFIX}/{name}", WithDecryption=True)["Parameter"]["Value"]
        except ClientError:
            return None

    def put(name, value, secure=True):
        ssm.put_parameter(Name=f"{PREFIX}/{name}", Value=value, Type="SecureString" if secure else "String",
                          Overwrite=True)

    vals = {
        "access-code": access_code or get("access-code") or f"cloud-{secrets.randbelow(9000) + 1000}",
        "origin-secret": get("origin-secret") or secrets.token_urlsafe(32),
        "neo4j-password": get("neo4j-password") or secrets.token_urlsafe(18),
    }
    for k, v in vals.items():
        put(k, v)
    put("bedrock-model", model, secure=False)
    put("blocked-models", blocked or "none", secure=False)
    return vals


def lookup_policies(cf) -> dict:
    want = {"CachePolicyId": ("list_cache_policies", "CachePolicyList", "Managed-CachingDisabled"),
            "OriginRequestPolicyId": ("list_origin_request_policies", "OriginRequestPolicyList",
                                      "Managed-AllViewerExceptHostHeader"),
            "ResponseHeadersPolicyId": ("list_response_headers_policies", "ResponseHeadersPolicyList",
                                        "Managed-SecurityHeadersPolicy")}
    out = {}
    for param, (fn, key, name) in want.items():
        for it in getattr(cf, fn)(Type="managed")[key]["Items"]:
            pol = next(v for k, v in it.items() if k.endswith("Policy"))
            cfg = next(v for k, v in pol.items() if k.endswith("Config"))
            if cfg["Name"] == name:
                out[param] = pol["Id"]
    return out


def network(ec2) -> tuple[str, str]:
    vpcs = [v for v in ec2.describe_vpcs()["Vpcs"] if v.get("IsDefault")] or ec2.describe_vpcs()["Vpcs"]
    vpc = vpcs[0]["VpcId"]
    subs = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["Subnets"]
    subs = [s for s in subs if s.get("MapPublicIpOnLaunch")] or subs
    # us-east-1e lacks newer instance types; prefer a/b/c/d/f
    subs.sort(key=lambda s: (s["AvailabilityZone"].endswith("e"), s["AvailabilityZone"]))
    return vpc, subs[0]["SubnetId"]


def pick_ami(ec2, ssm, instance_id: str | None) -> str:
    """The running instance's AMI on updates (a different AMI would replace the server); the latest AL2023 on create."""
    if instance_id:
        try:
            return ec2.describe_instances(InstanceIds=[instance_id])["Reservations"][0]["Instances"][0]["ImageId"]
        except (ClientError, IndexError, KeyError):
            pass
    return ssm.get_parameter(Name=AMI_PARAM)["Parameter"]["Value"]


def stack_outputs(cfn) -> dict | None:
    try:
        st = cfn.describe_stacks(StackName=STACK)["Stacks"][0]
    except ClientError:
        return None
    return {"status": st["StackStatus"], **{o["OutputKey"]: o["OutputValue"] for o in st.get("Outputs", [])}}


def wait_stack(cfn, verb: str) -> dict:
    log(f"waiting for stack {verb} (CloudFront takes ~5-10 min)…")
    while True:
        st = cfn.describe_stacks(StackName=STACK)["Stacks"][0]["StackStatus"]
        if st.endswith("_COMPLETE") and "ROLLBACK" not in st:
            return stack_outputs(cfn)
        if st.endswith("_FAILED") or "ROLLBACK" in st:
            ev = cfn.describe_stack_events(StackName=STACK)["StackEvents"]
            bad = [f"{e['LogicalResourceId']}: {e.get('ResourceStatusReason')}" for e in ev if "FAILED" in e["ResourceStatus"]][:6]
            raise SystemExit(f"Stack {st}:\n  " + "\n  ".join(bad))
        time.sleep(15)


def wait_health(url: str, code: str, minutes: int = 20) -> dict:
    log(f"waiting for {url}/api/health (first boot builds the image: ~5-8 min)…")
    deadline = time.time() + minutes * 60
    last = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=10) as r:
                h = json.loads(r.read())
                if h.get("ok"):
                    return h
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)[:80]
            if msg != last:
                log(f"  not ready yet: {msg}")
                last = msg
        time.sleep(15)
    raise SystemExit("Timed out waiting for the app; check /var/log/planner-setup.log via Session Manager.")


def redeploy(ssm, instance_id: str, bucket: str, key: str, region: str) -> None:
    log("updating the running instance through SSM Run Command…")
    # A freshly launched instance is still running its first-boot setup (dnf, docker build); wait for it to finish.
    cmd = ("cloud-init status --wait > /dev/null 2>&1 || true; "
           f"aws s3 cp --region {region} s3://{bucket}/deploy/server_setup.sh /opt/planner/server_setup.sh && "
           f"bash /opt/planner/server_setup.sh {bucket} {key} {PREFIX} {region}")
    r = ssm.send_command(InstanceIds=[instance_id], DocumentName="AWS-RunShellScript",
                         Parameters={"commands": [cmd], "executionTimeout": ["1800"]}, TimeoutSeconds=600)
    cid = r["Command"]["CommandId"]
    while True:
        time.sleep(10)
        try:
            inv = ssm.get_command_invocation(CommandId=cid, InstanceId=instance_id)
        except ClientError:
            continue
        if inv["Status"] in ("Success", "Failed", "Cancelled", "TimedOut"):
            print(inv.get("StandardOutputContent", "")[-1500:])
            if inv["Status"] != "Success":
                print(inv.get("StandardErrorContent", "")[-1500:])
                raise SystemExit(f"Redeploy {inv['Status']}")
            return


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--instance-type", default="t3.medium")
    ap.add_argument("--model", default=p1.config.DEFAULT_MODELS["bedrock"], help="Bedrock model id for the agents")
    ap.add_argument("--blocked-models", default=DEFAULT_BLOCKED)
    ap.add_argument("--access-code", default=None, help="Set/replace the visitor access code")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()

    sess = boto3.Session(region_name=a.region)
    cfn, s3, ssm, ec2, cf = (sess.client(x) for x in ("cloudformation", "s3", "ssm", "ec2", "cloudfront"))
    account = sess.client("sts").get_caller_identity()["Account"]
    if a.status:
        out = stack_outputs(cfn)
        print(json.dumps(out, indent=2))
        if out and out.get("Url"):
            print(json.dumps(wait_health(out["Url"], "", minutes=1), indent=2))
        return 0

    bucket = f"migration-planner-artifacts-{account}-{a.region}"
    ensure_bucket(s3, bucket, a.region)
    key = f"bundles/app-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.tgz"
    bundle = make_bundle()
    s3.put_object(Bucket=bucket, Key=key, Body=bundle)
    s3.upload_file(str(ROOT / "deploy" / "server_setup.sh"), bucket, "deploy/server_setup.sh")
    log(f"uploaded bundle s3://{bucket}/{key} ({len(bundle) / 1e6:.1f} MB)")
    model_id = a.model.split(":", 1)[1] if a.model.startswith("bedrock:") else a.model  # bare Bedrock id
    vals = ensure_params(ssm, model_id, a.blocked_models, a.access_code)

    existing = stack_outputs(cfn)
    if existing and existing["status"] in ("ROLLBACK_COMPLETE", "ROLLBACK_FAILED", "DELETE_FAILED"):
        log(f"previous stack is {existing['status']}; deleting it first")
        cfn.delete_stack(StackName=STACK)
        cfn.get_waiter("stack_delete_complete").wait(StackName=STACK)
        existing = None

    vpc, subnet = network(ec2)
    plist = ec2.describe_managed_prefix_lists(Filters=[{"Name": "prefix-list-name", "Values": [
        "com.amazonaws.global.cloudfront.origin-facing"]}])["PrefixLists"][0]["PrefixListId"]
    params = {"BundleBucket": bucket, "BundleKey": key, "OriginSecret": vals["origin-secret"],
              "CloudFrontPrefixList": plist, "VpcId": vpc, "SubnetId": subnet, "InstanceType": a.instance_type,
              "ParamPrefix": PREFIX, "AmiId": pick_ami(ec2, ssm, (existing or {}).get("InstanceId")),
              **lookup_policies(cf)}
    body = (ROOT / "deploy" / "cloudformation.yml").read_text(encoding="utf-8")
    cfn_params = [{"ParameterKey": k, "ParameterValue": v} for k, v in params.items()]

    if existing is None:
        log(f"creating stack {STACK} (vpc {vpc}, subnet {subnet}, {a.instance_type})")
        cfn.create_stack(StackName=STACK, TemplateBody=body, Parameters=cfn_params, Tags=TAGS,
                         Capabilities=["CAPABILITY_IAM"], OnFailure="ROLLBACK")
        out = wait_stack(cfn, "creation")
    else:
        # BundleKey changes only the user data of a running instance, so keep the old value to avoid a
        # stop/start, and roll the new code out with SSM Run Command instead.
        old = {p["ParameterKey"]: p.get("ParameterValue") for p in
               cfn.describe_stacks(StackName=STACK)["Stacks"][0]["Parameters"]}
        upd = [{"ParameterKey": k, "ParameterValue": old.get("BundleKey", v) if k == "BundleKey" else v}
               for k, v in params.items()]
        try:
            cfn.update_stack(StackName=STACK, TemplateBody=body, Parameters=upd, Tags=TAGS,
                             Capabilities=["CAPABILITY_IAM"])
            out = wait_stack(cfn, "update")
        except ClientError as exc:
            if "No updates are to be performed" not in str(exc):
                raise
            out = stack_outputs(cfn)
        redeploy(ssm, out["InstanceId"], bucket, key, a.region)

    url = out["Url"]
    health = wait_health(url, vals["access-code"])
    state = {"url": url, "access_code": vals["access-code"], "share_link": f"{url}/?code={vals['access-code']}",
             "instance_id": out["InstanceId"], "distribution_id": out["DistributionId"], "origin_ip": out["OriginIp"],
             "bucket": bucket, "bundle": key, "model": health.get("default_model"), "neo4j": health.get("neo4j"),
             "deployed_at": datetime.now().isoformat(timespec="seconds")}
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    log("DEPLOYED")
    print(json.dumps(state, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
