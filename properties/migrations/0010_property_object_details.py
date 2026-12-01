from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("properties", "0009_property_videos"),
    ]

    operations = [
        migrations.AddField(
            model_name="property",
            name="object_area_m2",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text="Объектын хэмжээ (м²)",
                max_digits=10,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_construction",
            field=models.CharField(
                blank=True,
                choices=[
                    ("cast_rc", "Цутгамал төмөр бетон"),
                    ("precast_rc", "Угсармал төмөр бетон"),
                    ("brick", "Тоосгон"),
                    ("block", "Блокон"),
                    ("steel_frame", "Төмөр карказан"),
                    ("wood", "Модон"),
                    ("mixed", "Холимог хийцлэл"),
                    ("other", "Бусад"),
                ],
                default="",
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_electricity",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Тог цахилгаан — олон сонголт",
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_floors",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Объектын давхар",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_heating",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Дулаан хангамж — олон сонголт",
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_price",
            field=models.DecimalField(
                blank=True,
                decimal_places=0,
                help_text="Объектын үнэ",
                max_digits=14,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_price_negotiable",
            field=models.BooleanField(
                default=False,
                help_text="Объектын үнэ тохиролцоно",
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_water",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Цэвэр бохир — олон сонголт",
            ),
        ),
        migrations.AddField(
            model_name="property",
            name="object_year_built",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Объект ашиглалтад орсон он",
                null=True,
            ),
        ),
    ]
