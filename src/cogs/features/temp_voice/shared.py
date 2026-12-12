"""The prefix, the time zone and the one service the temporary-voice parts share."""

from datetime import timedelta
from datetime import timezone

from src.services.temp_voice_service import TempVoiceService

TZ_OFFSET = timezone(timedelta(hours=8))
ENVC_PREFIX = "envc*"

_service = TempVoiceService()
