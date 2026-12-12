"""The /pet command group, shared by the modules that add commands to it."""

from discord import app_commands

# A personal companion: also usable in DMs and servers without the bot.
pet = app_commands.Group(
    name="pet",
    description="Raise a companion and send it on expeditions",
    allowed_installs=app_commands.AppInstallationType(guild=True, user=True),
    allowed_contexts=app_commands.AppCommandContext(
        guild=True, dm_channel=True, private_channel=True
    ),
)
