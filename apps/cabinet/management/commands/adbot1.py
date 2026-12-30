from django.core.management.base import BaseCommand
import json
import logging
import time

from groq import Groq, RateLimitError

from db import get_db_handle as db

logger = logging.getLogger(__name__)

data = json.load(open('adbot.json'))
GROQ_API_KEY = data['groq_api_key']
client = Groq(api_key=GROQ_API_KEY)

RATE_LIMIT_SLEEP = 300   # пауза при 429, сек (5 минут)
MAX_RETRIES = 5          # сколько раз повторять запрос после 429


def create_with_retry(**kwargs):
    """Вызов Groq: при 429 ждём 5 минут и повторяем тот же запрос."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return client.chat.completions.create(**kwargs)
        except RateLimitError:
            logger.warning(
                'Groq 429, попытка %s/%s, жду %s сек', attempt, MAX_RETRIES, RATE_LIMIT_SLEEP
            )
            time.sleep(RATE_LIMIT_SLEEP)
    raise RuntimeError('Groq: лимит запросов не сбросился')


def check_ad_ai(
    image_urls: list[str],
    prompt: str,
    *,
    model: str = "qwen/qwen3.8-27b",
) -> str:

    batches = [image_urls[i:i + 3] for i in range(0, len(image_urls), 3)] or [[]]

    for i, batch in enumerate(batches):
        content: list[dict] = [{"type": "text", "text": prompt}]

        for url in batch:
            content.append({"type": "image_url", "image_url": {"url": 'https://korshiles.kz/' + url}})

        response = create_with_retry(
            model=model,
            temperature=0,
            max_tokens=8,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Ты модератор объявлений на подселение. Тебе передаем текст объявления и несколько фотографий если есть. "
                        "Твоя задача - определить, нет ли в объявлении нарушений правил публикации. "
                        "Отвечай строго одним из двух вариантов: yes или skip. "
                        "Если есть нарушения, ответь skip. Если нарушений нет, ответь yes. "
                        "Если сомневаешься, выбирай skip. "
                        "Никаких пояснений, знаков препинания и лишних слов."
                    ),
                },
                {"role": "user", "content": content},
            ],
        )

        raw = (response.choices[0].message.content or "").strip().lower()
        if raw != "yes":
            return "skip"

        if i < len(batches) - 1:
            time.sleep(120)

    return "yes"


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        col = db()['ads']
        while True:
            ad = col.find_one({'publish': False, 'skip': {'$exists': False}})
            if ad:
                try:
                    result = check_ad_ai(ad.get('photos') or [], ad['info'])
                except Exception:
                    # Ошибка сети, 5xx или лимит так и не сбросился:
                    # объявление не помечаем, оно проверится в следующем круге
                    logger.exception('Ошибка проверки объявления %s', ad.get('ad'))
                else:
                    if result == 'yes':
                        # Пока шла проверка, модератор мог отклонить объявление
                        col.update_one(
                            {'_id': ad['_id'], 'skip': {'$exists': False}},
                            {'$set': {'publish': True}},
                        )
                    else:
                        col.update_one({'_id': ad['_id']}, {'$set': {'skip': True}})
            time.sleep(300)  # Wait for 5 minutes before checking again
