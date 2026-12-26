from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [("core", "0002_leadershipmember")]

    operations = [
        migrations.RemoveField(model_name="sitesettings", name="founder_name"),
        migrations.RemoveField(model_name="sitesettings", name="founder_bio"),
        migrations.RemoveField(model_name="sitesettings", name="ceo_name"),
        migrations.RemoveField(model_name="sitesettings", name="ceo_bio"),
    ]
