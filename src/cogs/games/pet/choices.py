"""The choices the /pet commands offer."""

from discord import app_commands

from src.services import pet_rules as rules

SPECIES_CHOICES = [
    app_commands.Choice(name="Fable", value="fable"),
    app_commands.Choice(name="Ark", value="ark"),
    app_commands.Choice(name="Nova", value="nova"),
]
ZONE_CHOICES = [
    app_commands.Choice(name="Breeze Meadow", value="breeze_meadow"),
    app_commands.Choice(name="Mistveil Mine", value="mistveil_mine"),
    app_commands.Choice(name="Frostvein Cavern", value="frostvein_cavern"),
    app_commands.Choice(name="Corona Ruins", value="corona_ruins"),
    app_commands.Choice(name="Streamsilver Abyss", value="streamsilver_abyss"),
]
TRIP_CHOICES = [
    app_commands.Choice(name="30 minutes", value="0.5"),
    app_commands.Choice(name="2 hours", value="2"),
    app_commands.Choice(name="8 hours", value="8"),
]
STAT_CHOICES = [
    app_commands.Choice(name="HP", value="hp"),
    app_commands.Choice(name="Attack", value="atk"),
    app_commands.Choice(name="Defence", value="def"),
    app_commands.Choice(name="Speed", value="spd"),
]
NATURE_CHOICES = [
    app_commands.Choice(name="Brave", value="brave"),
    app_commands.Choice(name="Fierce", value="fierce"),
    app_commands.Choice(name="Bold", value="bold"),
    app_commands.Choice(name="Steady", value="steady"),
    app_commands.Choice(name="Patient", value="patient"),
    app_commands.Choice(name="Guarded", value="guarded"),
    app_commands.Choice(name="Lively", value="lively"),
    app_commands.Choice(name="Nimble", value="nimble"),
    app_commands.Choice(name="Restless", value="restless"),
    app_commands.Choice(name="Hardy", value="hardy"),
    app_commands.Choice(name="Calm", value="calm"),
    app_commands.Choice(name="Gentle", value="gentle"),
]
SHOP_CHOICES = [
    app_commands.Choice(name="Stardust Sand", value=rules.SAND),
    app_commands.Choice(name="Aether Iron Ore", value=rules.IRON),
]
