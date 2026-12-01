"""Delete everything deploy/aws_deploy.py created (stack, SSM parameters, artifacts bucket).

    python deploy/aws_teardown.py            # asks for confirmation
    python deploy/aws_teardown.py --yes

Stops all charges for the demo: EC2 instance, Elastic IP, CloudFront distribution, S3 artifacts.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import p1.config  # noqa: E402,F401
import boto3  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402

STACK, PREFIX = "migration-planner", "/migration-planner"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    sess = boto3.Session(region_name=a.region)
    account = sess.client("sts").get_caller_identity()["Account"]
    bucket = f"migration-planner-artifacts-{account}-{a.region}"
    if not a.yes and input(f"Delete stack '{STACK}', SSM {PREFIX}/*, and bucket {bucket}? [y/N] ").strip().lower() != "y":
        return 1
    cfn = sess.client("cloudformation")
    try:
        cfn.delete_stack(StackName=STACK)
        print("deleting stack (CloudFront takes several minutes)…")
        cfn.get_waiter("stack_delete_complete").wait(StackName=STACK, WaiterConfig={"Delay": 20, "MaxAttempts": 120})
        print("stack deleted")
    except ClientError as exc:
        print(f"stack: {exc}")
    ssm = sess.client("ssm")
    names = [p["Name"] for p in ssm.get_parameters_by_path(Path=PREFIX, Recursive=True)["Parameters"]]
    if names:
        ssm.delete_parameters(Names=names)
        print(f"deleted {len(names)} SSM parameters")
    s3 = sess.resource("s3")
    try:
        b = s3.Bucket(bucket)
        b.objects.all().delete()
        b.delete()
        print(f"deleted bucket {bucket}")
    except ClientError as exc:
        print(f"bucket: {exc}")
    (Path(__file__).resolve().parent / ".deploy-state.json").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
