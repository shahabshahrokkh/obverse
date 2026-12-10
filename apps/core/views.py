"""Core utility views (healthcheck and protected internal cron endpoints)."""

import hmac
import logging
from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)


class HealthCheckView(View):
    """
    Stateless healthcheck endpoint for Render and UptimeRobot.

    Avoids touching sessions or creating guest carts on periodic pings.
    """

    def get(self, request):
        response = JsonResponse(
            {
                "status": "ok",
                "store": settings.STORE_NAME,
            }
        )
        response["Cache-Control"] = "no-store"
        return response

    def head(self, request):
        return self.get(request)


@method_decorator(csrf_exempt, name="dispatch")
class InternalCronMaintenanceView(View):
    """
    POST-only endpoint for external schedulers (e.g. cron-job.org, GitHub Actions).

    Authenticated via CRON_SECRET compared with hmac.compare_digest.
    Never logs the secret value. Runs idempotent maintenance commands.
    """

    http_method_names = ["post"]

    def _extract_secret(self, request) -> str:
        header_secret = request.headers.get("X-Cron-Secret", "").strip()
        if header_secret:
            return header_secret
        auth_header = request.headers.get("Authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            return auth_header[7:].strip()
        return ""

    def post(self, request):
        expected_secret = getattr(settings, "CRON_SECRET", "").strip()
        provided_secret = self._extract_secret(request)

        if (
            not expected_secret
            or not provided_secret
            or not hmac.compare_digest(provided_secret, expected_secret)
        ):
            logger.warning("Rejected internal cron maintenance request.")
            response = JsonResponse({"detail": "forbidden"}, status=403)
            response["Cache-Control"] = "no-store"
            return response

        expire_out = StringIO()
        reverify_out = StringIO()
        call_command("expire_unpaid_orders", stdout=expire_out)
        call_command("reverify_unknown_payments", stdout=reverify_out)

        logger.info("Completed internal cron maintenance run.")
        response = JsonResponse(
            {
                "status": "ok",
                "tasks": ["expire_unpaid_orders", "reverify_unknown_payments"],
            }
        )
        response["Cache-Control"] = "no-store"
        return response
