import fcntl
import time
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.db.models import F
from django.utils import timezone
from cinetra.site.models import VideoJob
from cinetra.site.lifecycle import job_mutation_lock
from cinetra.site.planning import execute_planning


class Command(BaseCommand):
    help = "Write queued lesson drafts, preserving completed stages across restarts."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        with (settings.DATA_DIR / "planning-worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CommandError("A planning worker is already running.")
            with job_mutation_lock():
                VideoJob.objects.filter(status="planning").update(
                    status="planning_queued", stage="Resuming saved writing progress…", updated_at=timezone.now())
            self.stdout.write("Cinetra planning worker ready.")
            while True:
                close_old_connections()
                (settings.DATA_DIR / "planning-heartbeat").touch()
                with job_mutation_lock():
                    job = VideoJob.objects.filter(status="planning_queued").order_by("updated_at", "created_at").first()
                    claimed = job and VideoJob.objects.filter(pk=job.pk, status="planning_queued").update(
                        status="planning", planning_attempts=F("planning_attempts") + 1,
                        stage="Preparing the writing brief…", error="", updated_at=timezone.now())
                    if claimed:
                        job.refresh_from_db()
                if claimed:
                    execute_planning(job)
                elif not options["once"]:
                    time.sleep(2)
                if options["once"]:
                    break
