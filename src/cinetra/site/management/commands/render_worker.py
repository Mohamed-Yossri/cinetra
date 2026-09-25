import fcntl
import time
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.db.models import F
from django.utils import timezone
from cinetra.site.models import VideoJob
from cinetra.site.services import execute_job


class Command(BaseCommand):
    help = "Process the persistent render queue with one renderer at a time."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        with (settings.DATA_DIR / "worker.lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CommandError("A render worker is already running.")
            # With the exclusive lock, any rendering rows left behind belong to an interrupted worker.
            VideoJob.objects.filter(status="rendering").update(
                status="failed",
                error="The worker was restarted during rendering. Retry to continue.",
                stage="Render interrupted.",
                updated_at=timezone.now(),
            )
            self.stdout.write("Cinetra render worker ready.")
            while True:
                close_old_connections()
                (settings.DATA_DIR / "worker-heartbeat").touch()
                job = (
                    VideoJob.objects.filter(status="queued")
                    .order_by("approved_at")
                    .first()
                )
                if job and VideoJob.objects.filter(pk=job.pk, status="queued").update(
                    status="rendering",
                    progress=5,
                    stage="Preparing your scenes…",
                    attempts=F("attempts") + 1,
                    updated_at=timezone.now(),
                ):
                    job.refresh_from_db()
                    execute_job(job)
                elif options["once"]:
                    break
                else:
                    time.sleep(2)
                if options["once"]:
                    break
