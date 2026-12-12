"""The command groups of server management, shared by the modules that add commands to them."""

from discord import app_commands

# Repository tracking commands
repo_track = app_commands.Group(
    name="repo_track", description="Follow repository updates and pull requests"
)

# Role management commands
role = app_commands.Group(name="role", description="Role commands")

# Emoji management commands
emoji = app_commands.Group(name="emoji", description="Emoji commands")

# Welcome message commands
welcome = app_commands.Group(name="welcome", description="Welcome messages")

# Auto role commands
auto_role = app_commands.Group(name="auto_role", description="Automatic roles")
