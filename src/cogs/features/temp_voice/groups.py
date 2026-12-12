"""The /temp_voice command group, shared by the modules that add commands to it."""

from discord import app_commands

temp_voice = app_commands.Group(
    name="temp_voice",
    description="Temporary voice channels (admins only)",
)
