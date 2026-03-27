from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        (
            "chat",
            "0001_initial",
        ),
    ]

    operations = [
        migrations.RunSQL(
            """
            CREATE TABLE IF NOT EXISTS chat_message_history (
                id SERIAL PRIMARY KEY,
                session_id VARCHAR(255) NOT NULL,
                message JSONB NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_chat_message_history_session_id ON chat_message_history (session_id);
            """,
            """
            DROP TABLE IF EXISTS chat_message_history;
            """,
        )
    ]
