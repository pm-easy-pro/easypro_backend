from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("properties", "0008_property_has_object_contact_phone"),
    ]

    operations = [
        migrations.AddField(
            model_name="property",
            name="videos",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Зар дээрх бичлэгийн URL жагсаалт",
            ),
        ),
    ]
