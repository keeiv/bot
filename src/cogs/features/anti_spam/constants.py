"""Numbers and names the anti-spam cog's parts share."""

import discord

# Audit log actions that count toward anti-nuke
AUDIT_KINDS = {
    discord.AuditLogAction.channel_delete: "channel_delete",
    discord.AuditLogAction.channel_create: "channel_create",
    discord.AuditLogAction.role_delete: "role_delete",
    discord.AuditLogAction.ban: "ban",
    discord.AuditLogAction.kick: "kick",
    discord.AuditLogAction.member_prune: "prune",
    discord.AuditLogAction.webhook_create: "webhook_create",
}
# Kick if these permissions remain once the roles are gone (a bot's own integration role, for example)
DANGEROUS_PERMISSIONS = (
    "administrator",
    "manage_guild",
    "manage_channels",
    "manage_roles",
    "manage_webhooks",
    "ban_members",
    "kick_members",
)
# Join actions are reported together after a few seconds, so a raid does not flood the log channel
JOIN_REPORT_DELAY = 5.0
JOIN_REPORT_LINES = 20
GREEN = discord.Color.from_rgb(46, 204, 113)
