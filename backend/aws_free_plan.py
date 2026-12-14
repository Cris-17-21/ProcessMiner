"""Shared AWS Free plan gate for web requests with side effects."""
from boto3 import client
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


class FreePlanRequired(Exception):
    pass


def require_free_plan():
    try:
        plan = client(
            "freetier", region_name="us-east-1",
            config=Config(connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1}),
        ).get_account_plan_state()
    except (BotoCoreError, ClientError) as exc:
        raise FreePlanRequired("No se pudo confirmar el plan Free activo.") from exc
    if plan.get("accountPlanType") != "FREE" or plan.get("accountPlanStatus") != "ACTIVE":
        raise FreePlanRequired("La demo requiere un plan Free activo.")
