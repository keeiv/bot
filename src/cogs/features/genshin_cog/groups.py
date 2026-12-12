"""The /mhy command group, shared by the modules that add commands to it."""

from discord import app_commands

# Personal tool: also usable in DMs and servers without the bot.
mhy_group = app_commands.Group(
    name="mhy",
    description="HoYoLAB / Miyoushe",
    allowed_installs=app_commands.AppInstallationType(guild=True, user=True),
    allowed_contexts=app_commands.AppCommandContext(
        guild=True, dm_channel=True, private_channel=True
    ),
)
