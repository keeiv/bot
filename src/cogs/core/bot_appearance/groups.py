"""The /bot_appearance command group, shared by the modules that add commands to it."""

import discord
from discord import app_commands

appearance_group = app_commands.Group(
    name="bot_appearance",
    description="The bot's appearance in this server",
    default_permissions=discord.Permissions(administrator=True),
)
