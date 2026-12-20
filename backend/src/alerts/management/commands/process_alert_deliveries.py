"""process_alert_deliveries — send pending alert emails (#78).

Run after sync (e.g. from the scheduler entrypoint or manually). Idempotent:
re-running never double-sends; failed deliveries retry on the next run.
"""

from django.core.management.base import BaseCommand

from alerts.services.delivery import process_alert_deliveries


class Command(BaseCommand):
    help = "Create and send alert email deliveries for recorded alert events."

    def handle(self, *args, **options):
        result = process_alert_deliveries()
        self.stdout.write(
            "Alert deliveries: created={created} sent={sent} "
            "failed={failed} dropped={dropped}".format(**result)
        )
        for key in ("failed",):
            if result[key]:
                self.stderr.write(
                    f"{result[key]} alert delivery failure(s) — see logs; "
                    "they will retry on the next run."
                )
