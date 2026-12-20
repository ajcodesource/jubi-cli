import click
from pyfiglet import Figlet

from jubi.client import commands


class JubiGroup(click.Group):
    def format_help(self, ctx, formatter):
        click.echo(Figlet(font="3D-ASCII").renderText("Jubi"))
        super().format_help(ctx, formatter)


@click.group(cls=JubiGroup)
def cli():
    """Welcome to Jubi. A job tracker CLI made by Akli Amrous"""


cli.add_command(commands.add)
cli.add_command(commands.list_jobs)
cli.add_command(commands.delete)
cli.add_command(commands.update)
cli.add_command(commands.analyze)
cli.add_command(commands.upload)
cli.add_command(commands.history)
cli.add_command(commands.resumes)
cli.add_command(commands.login)
