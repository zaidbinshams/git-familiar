"""Writes answers with Google's Gemini API, moving on when a model is unavailable."""

import logging
import time

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from core.providers.base import DailyQuotaReached, ProviderBusy, ProviderError
from core.providers.gemini import DAILY_QUOTA_MESSAGE, create_client, is_daily_limit

logger = logging.getLogger(__name__)

# How long to leave out a model after its quota for the day is used up. We don't know
# exactly when Google resets it, so we try again now and then.
SKIP_SECONDS = 30 * 60


class GeminiChat:
    def __init__(
        self,
        api_key: str,
        models: list[str],
        client: genai.Client | None = None,
        clock=time.monotonic,
    ):
        """The models are tried in order. Tests pass their own `client` and `clock`."""
        # No repeated attempts: the next model is usually free at once.
        self._client = client or (create_client(api_key, attempts=1) if api_key else None)
        self._models = models
        self._clock = clock
        self._skip_until: dict[str, float] = {}

    async def generate[T: BaseModel](
        self, instructions: str, content: str, schema: type[T]
    ) -> T:
        if self._client is None:
            raise ProviderError("The AI service is not set up: GEMINI_API_KEY is missing.")

        now = self._clock()
        models = [m for m in self._models if self._skip_until.get(m, 0) <= now]
        has_quota = False
        for model in models:
            try:
                response = await self._client.aio.models.generate_content(
                    model=model,
                    contents=content,
                    config=types.GenerateContentConfig(
                        system_instruction=instructions,
                        response_mime_type="application/json",
                        response_schema=schema,
                    ),
                )
                return schema.model_validate_json(response.text or "")
            except ValidationError:
                # Without the error itself, which contains what the model wrote.
                logger.warning("%s gave an answer in the wrong structure", model)
                has_quota = True
            except errors.APIError as error:
                if error.code in (400, 401, 403):
                    # Our mistake, such as a wrong key. No other model would help.
                    logger.error("Gemini answered with %s: %s", error.code, error.message)
                    raise ProviderError("The AI service refused the request.") from error
                logger.warning("%s failed with status %s", model, error.code)
                if error.code == 429 and is_daily_limit(error):
                    self._skip_until[model] = now + SKIP_SECONDS
                else:
                    has_quota = True
            except httpx2.HTTPError as error:
                logger.warning("%s could not be reached: %r", model, error)
                has_quota = True

        if not has_quota:
            raise DailyQuotaReached(DAILY_QUOTA_MESSAGE)
        raise ProviderBusy("The AI service is busy. Try again in a minute.")
