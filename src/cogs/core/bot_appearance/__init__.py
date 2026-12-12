"""The bot's appearance in a server: the cog."""

from discord.ext import commands

from src.cogs.core.bot_appearance.appearance_commands import AppearanceCommands
from src.cogs.core.bot_appearance.groups import appearance_group
from src.cogs.core.bot_appearance.review import Review
from src.services.appearance_service import AppearanceService
from src.services.moderation_remote import ImageReviewService


class BotAppearance(
    Review,
    AppearanceCommands,
    commands.Cog,
):
    """Per-server appearance of the bot."""

    # The parts add their commands to these groups.
    appearance_group = appearance_group

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.service = AppearanceService()
        self.review = ImageReviewService()


async def setup(bot: commands.Bot) -> None:
    """Load the cog."""
    await bot.add_cog(BotAppearance(bot))
