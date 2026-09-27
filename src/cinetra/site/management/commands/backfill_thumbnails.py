from django.core.management.base import BaseCommand
from cinetra.site.models import VideoJob
from cinetra.site.services import job_directory
from cinetra.site.library import make_thumbnail, thumbnail_ready


class Command(BaseCommand):
    help = "Create missing private thumbnails from completed videos; no AI or rerender."

    def handle(self, **options):
        created = missing = 0
        for job in VideoJob.objects.filter(status="complete").iterator():
            if thumbnail_ready(job):
                continue
            if make_thumbnail(job_directory(job), job.output_manifest):
                created += 1
            else:
                missing += 1
        self.stdout.write(f"Created {created} thumbnails; {missing} unavailable exports skipped.")
