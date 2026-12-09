"""Core utility views (lightweight healthcheck without DB/session writes)."""

from django.conf import settings
from django.http import JsonResponse
from django.views import View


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
