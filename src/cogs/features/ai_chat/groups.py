"""The /ai command group, shared by the modules that add commands to it."""

from discord import app_commands

ai_group = app_commands.Group(name="ai", description="Chat with an AI character")
