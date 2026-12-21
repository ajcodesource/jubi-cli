from contextlib import contextmanager

import click
import psycopg

from jubi.api.config.config import get_config
from jubi.api.core.repository.auth_repository import AuthRepository
from jubi.api.core.repository.migrations.runner import MigrationsRunner
from jubi.api.core.services.auth_service import AuthService
from jubi.exceptions.exceptions import JubiAuthenticationError, UserAlreadyExistsError


@contextmanager
def _connection():
    with psycopg.connect(get_config().database, autocommit=True) as conn:
        yield conn


@contextmanager
def _auth_service():
    with _connection() as conn:
        auth_repo = AuthRepository(conn)
        service = AuthService(auth_repo)
        yield service


@contextmanager
def _migration_runner():
    with _connection() as conn:
        runner = MigrationsRunner(conn)
        yield runner


@click.group()
def cli():
    """Secret Jubi Admin Commands. Run on the Server"""


@cli.command(name="create-user", help="Create a new user")
@click.option("username", "--username", prompt="Username")
@click.password_option()
def create_user(username, password):
    with _auth_service() as auth:
        try:
            date_created, api_key = auth.add_user(username, password)
        except UserAlreadyExistsError:
            raise click.ClickException("This user already exists")

        click.echo(
            f"Successfully created account for {username} on {date_created.date()}."
        )
        click.echo(f"API KEY: {api_key}")
        click.echo(
            "Please copy this key and store it somewhere. It will not be shown again."
        )


@cli.command(
    name="rotate-key", help="Revoke active API keys from user and generate a new one"
)
@click.argument("username", required=True)
def rotate_key(username):
    with _auth_service() as auth:
        try:
            api_key = auth.rotate_key(username)
        except JubiAuthenticationError:
            raise click.ClickException("This user does not exist")

        click.echo("Successfully revoked all active keys.")
        click.echo(f"NEW API KEY: {api_key}")
        click.echo(
            "Please copy this key and store it somewhere. It will not be shown again."
        )


@cli.command(name="migrate", help="Perform database migration")
def migrate():
    click.echo("Running migrations.")
    with _migration_runner() as runner:
        runner.execute()
    click.echo("Migrations Complete!")
