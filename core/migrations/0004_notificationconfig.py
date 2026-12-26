from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("core", "0003_remove_fixed_leader_fields")]

    operations = [
        migrations.CreateModel(
            name="NotificationConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("smtp_host", models.CharField(blank=True, help_text="e.g. smtp.gmail.com. Leave blank to use the server's own email settings.", max_length=200, verbose_name="SMTP server")),
                ("smtp_port", models.PositiveIntegerField(default=587, verbose_name="Port")),
                ("security", models.CharField(choices=[("tls", "STARTTLS (usually port 587)"), ("ssl", "SSL (usually port 465)"), ("none", "None (testing only)")], default="tls", max_length=4)),
                ("username", models.CharField(blank=True, max_length=200)),
                ("password", models.CharField(blank=True, max_length=200)),
                ("from_name", models.CharField(blank=True, max_length=120, verbose_name="Sender name")),
                ("from_email", models.EmailField(blank=True, max_length=254, verbose_name="Sender email")),
                ("admin_emails", models.TextField(blank=True, help_text="One or more addresses, separated by commas or new lines. Blank uses the site contact email.", verbose_name="Admin recipients")),
                ("registered_student", models.BooleanField(default=True, verbose_name="Email the student")),
                ("registered_admin", models.BooleanField(default=True, verbose_name="Email the admins")),
                ("accepted_student", models.BooleanField(default=True, verbose_name="Email the student")),
                ("accepted_admin", models.BooleanField(default=True, verbose_name="Email the admins")),
                ("rejected_student", models.BooleanField(default=True, verbose_name="Email the student")),
                ("rejected_admin", models.BooleanField(default=True, verbose_name="Email the admins")),
            ],
            options={"verbose_name": "email settings", "verbose_name_plural": "email settings"},
        ),
    ]
