import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("properties", "0010_property_object_details"),
    ]

    operations = [
        migrations.CreateModel(
            name="PropertyViewEvent",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "viewer_key",
                    models.CharField(
                        db_index=True,
                        help_text="u:{user_id} or a:{anon_uuid}",
                        max_length=64,
                    ),
                ),
                ("session_key", models.CharField(blank=True, default="", max_length=64)),
                ("ip_hash", models.CharField(blank=True, default="", max_length=64)),
                ("user_agent", models.CharField(blank=True, default="", max_length=255)),
                ("viewed_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "property",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="view_events",
                        to="properties.property",
                    ),
                ),
                (
                    "viewer",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="property_view_events",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Зарын үзэлт",
                "verbose_name_plural": "Зарын үзэлтүүд",
                "ordering": ["-viewed_at"],
                "indexes": [
                    models.Index(
                        fields=["property", "viewer_key"],
                        name="properties__propert_ab4648_idx",
                    ),
                    models.Index(
                        fields=["property", "viewed_at"],
                        name="properties__propert_d90e61_idx",
                    ),
                ],
            },
        ),
    ]
