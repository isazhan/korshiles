from django.conf import settings
from django.core.management.base import BaseCommand
import base64
import json
import logging
import math
import time
from io import BytesIO
from urllib.request import urlopen

from groq import Groq, RateLimitError
from PIL import Image

from db import get_db_handle as db

logger = logging.getLogger(__name__)

data = json.load(open('adbot.json'))
GROQ_API_KEY = data['groq_api_key']
client = Groq(api_key=GROQ_API_KEY)

RATE_LIMIT_SLEEP = 300   # пауза при 429, сек (5 минут)
MAX_RETRIES = 5          # сколько раз повторять запрос после 429
COLLAGE_SIDE = 1920      # ширина коллажа, px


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


def read_photo(path):
    """Фото с диска, а если бот запущен не на сервере сайта, то по ссылке."""
    file = settings.BASE_DIR / path
    if file.exists():
        return file.read_bytes()
    with urlopen('https://korshiles.kz/' + path, timeout=30) as response:
        return response.read()


def make_collage(paths):
    """Склеивает фото в одну картинку: Groq считает токены за каждую картинку, а не за её размер."""
    cols = math.ceil(math.sqrt(len(paths)))
    rows = math.ceil(len(paths) / cols)
    cell = COLLAGE_SIDE // cols
    collage = Image.new('RGB', (cols * cell, rows * cell), 'white')
    for i, path in enumerate(paths):
        with Image.open(BytesIO(read_photo(path))) as source:
            img = source.convert('RGB')
        img.thumbnail((cell - 10, cell - 10))
        x = i % cols * cell + (cell - img.width) // 2
        y = i // cols * cell + (cell - img.height) // 2
        collage.paste(img, (x, y))
    buffer = BytesIO()
    collage.save(buffer, format='JPEG', quality=85)
    return 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode()


def check_ad_ai(
    image_urls: list[str],
    prompt: str,
    *,
    model: str = "qwen/qwen3.8-27b",
) -> str:

    content: list[dict] = [{"type": "text", "text": prompt}]
    if image_urls:
        content.append({"type": "image_url", "image_url": {"url": make_collage(image_urls)}})

    response = create_with_retry(
        model=model,
        temperature=0,
        max_tokens=8,
        messages=[
            {
                "role": "system",
                "content": (
                    "Ты модератор объявлений на подселение. Тебе передаем текст объявления и фотографии если есть, все в одной картинке. "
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
    return "yes" if raw == "yes" else "skip"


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
