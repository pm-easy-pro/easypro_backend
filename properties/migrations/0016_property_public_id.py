from django.db import migrations, models

import properties.slugs


def fill_public_ids(apps, schema_editor):
    Property = apps.get_model("properties", "Property")
    used = set(
        Property.objects.exclude(public_id__isnull=True).values_list("public_id", flat=True)
    )
    for prop in Property.objects.filter(public_id__isnull=True).only("pk"):
        value = properties.slugs.generate_public_id()
        while value in used:
            value = properties.slugs.generate_public_id()
        used.add(value)
        Property.objects.filter(pk=prop.pk).update(public_id=value)


class Migration(migrations.Migration):

    dependencies = [
        ("properties", "0015_property_promotions_expiry"),
    ]

    operations = [
        migrations.AddField(
            model_name="property",
            name="public_id",
            field=models.CharField(editable=False, max_length=12, null=True),
        ),
        migrations.RunPython(fill_public_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="property",
            name="public_id",
            field=models.CharField(
                default=properties.slugs.generate_public_id,
                editable=False,
                help_text="Холбоосонд харагдах санамсаргүй ID",
                max_length=12,
                unique=True,
            ),
        ),
    ]
