import click
from pyfiglet import Figlet

from jubi.client import cmd


class JubiGroup(click.Group):
    def format_help(self, ctx, formatter):
        click.echo(Figlet(font="3D-ASCII").renderText("Jubi"))
        super().format_help(ctx, formatter)


@click.group(cls=JubiGroup)
def cli():
    """Welcome to Jubi. A job tracker CLI made by Akli Amrous"""


cli.add_command(cmd.add)
cli.add_command(cmd.list_jobs)
cli.add_command(cmd.delete)
cli.add_command(cmd.update)
cli.add_command(cmd.analyze)
cli.add_command(cmd.upload)
cli.add_command(cmd.history)
cli.add_command(cmd.resumes)
cli.add_command(cmd.login)
