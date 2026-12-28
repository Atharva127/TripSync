from alembic import command


def test_down_one_and_up_again(alembic_config, migrated):
    command.downgrade(alembic_config, "-1")
    command.upgrade(alembic_config, "head")


def test_models_match_migrations(alembic_config, migrated):
    # Raises if a model changed without a migration.
    # Does not compare CHECK or EXCLUDE constraints; test_schema.py covers those.
    command.check(alembic_config)
