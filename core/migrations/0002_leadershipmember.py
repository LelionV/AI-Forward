from django.db import migrations, models


def copy_leaders(apps, schema_editor):
    """Move the old fixed Founder / CEO fields into leadership records."""
    SiteSettings = apps.get_model("core", "SiteSettings")
    LeadershipMember = apps.get_model("core", "LeadershipMember")
    # On a fresh install there is no settings row yet, so use the field defaults.
    site = SiteSettings.objects.first() or SiteSettings()
    if site.founder_name:
        LeadershipMember.objects.create(
            name=site.founder_name, role="Founder", bio=site.founder_bio,
            contact=f"Contact: {site.contact_email}", order=1,
            show_in_footer=True, signs_certificates=True,
        )
    if site.ceo_name:
        LeadershipMember.objects.create(
            name=site.ceo_name, role="Chief Executive Officer", bio=site.ceo_bio,
            contact=f"Domain: {site.website}", order=2, show_in_footer=True,
        )


class Migration(migrations.Migration):

    dependencies = [("core", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="LeadershipMember",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("role", models.CharField(help_text="Type any title, e.g. COO or Head of Training.", max_length=120)),
                ("bio", models.TextField(blank=True)),
                ("photo", models.ImageField(blank=True, help_text="A square photo works best.", upload_to="leadership/")),
                ("contact", models.CharField(blank=True, help_text="Shown below the bio.", max_length=160, verbose_name="Contact line")),
                ("order", models.PositiveIntegerField(default=0, help_text="Lower numbers appear first.")),
                ("is_active", models.BooleanField(default=True, verbose_name="Show on website")),
                ("show_in_footer", models.BooleanField(default=False)),
                ("signs_certificates", models.BooleanField(default=False, help_text="Name and role appear on certificates. If several are ticked, the first is used.")),
            ],
            options={"ordering": ["order", "id"]},
        ),
        migrations.RunPython(copy_leaders, migrations.RunPython.noop),
    ]
