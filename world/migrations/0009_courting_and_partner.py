from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('world', '0008_person_marital_status_person_spouse'),
    ]

    operations = [
        migrations.RenameField(
            model_name='person',
            old_name='spouse',
            new_name='partner',
        ),
        migrations.AlterField(
            model_name='person',
            name='marital_status',
            field=models.CharField(choices=[('single', 'Single'), ('courting', 'Courting'), ('married', 'Married'), ('widowed', 'Widowed')], default='single', max_length=8),
        ),
    ]
