"""The /anti_spam command group, shared by the modules that add commands to it."""

import discord
from discord import app_commands

anti_spam_group = app_commands.Group(
    name="anti_spam",
    description="Spam protection settings",
    default_permissions=discord.Permissions(administrator=True),
)
