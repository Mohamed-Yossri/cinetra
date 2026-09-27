from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from . import views
from .drafts import save_draft

urlpatterns = [
    path("", views.home, name="home"),
    path("demo.mp4", views.demo, name="demo"),
    path("demo.vtt", views.demo_captions, name="demo_captions"),
    path("demo-credits.txt", views.demo_credits, name="demo_credits"),
    path("demo-references.txt", views.demo_references, name="demo_references"),
    path("signup/", views.signup, name="signup"),
    path("signin/", views.SigninView.as_view(), name="signin"),
    path("signout/", auth.LogoutView.as_view(), name="signout"),
    path(
        "account/password/",
        auth.PasswordChangeView.as_view(
            template_name="site/password.html", success_url="/studio/"
        ),
        name="password",
    ),
    path("studio/", views.dashboard, name="dashboard"),
    path("studio/new/", views.create, name="create"),
    path("studio/new/lesson/", views.lesson_create, name="lesson_create"),
    path("studio/new/lesson/draft/", save_draft, name="save_creation_draft"),
    path("studio/<uuid:pk>/", views.job_detail, name="job"),
    path("studio/<uuid:pk>/asset/<str:beat_id>/", views.asset_preview, name="asset_preview"),
    path("studio/<uuid:pk>/check-images/", views.check_images, name="check_images"),
    path("studio/<uuid:pk>/scene/<int:index>/", views.edit_scene, name="edit_scene"),
    path("studio/<uuid:pk>/beat/<int:index>/", views.edit_beat, name="edit_beat"),
    path("studio/<uuid:pk>/revise/", views.revise_lesson, name="revise_lesson"),
    path("studio/<uuid:pk>/approve/", views.approve, name="approve"),
    path("studio/<uuid:pk>/status/", views.status, name="status"),
    path("studio/<uuid:pk>/cancel/", views.cancel, name="cancel"),
    path("studio/<uuid:pk>/resume-planning/", views.resume_planning, name="resume_planning"),
    path("studio/<uuid:pk>/delete/", views.delete, name="delete"),
    path("studio/<uuid:pk>/tutor/", views.ask_tutor, name="ask_tutor"),
    path("studio/<uuid:pk>/video/", views.video, name="video"),
    path("studio/<uuid:pk>/thumbnail/", views.thumbnail, name="thumbnail"),
    path("studio/<uuid:pk>/storyboard/", views.storyboard, name="storyboard"),
    path("studio/<uuid:pk>/captions/", views.captions, name="captions"),
    path("studio/<uuid:pk>/captions.vtt", views.captions_vtt, name="captions_vtt"),
    path("studio/<uuid:pk>/manifest/", views.manifest, name="manifest"),
    path("studio/<uuid:pk>/download/", views.download_bundle, name="download_bundle"),
    path("admin/", admin.site.urls),
]
