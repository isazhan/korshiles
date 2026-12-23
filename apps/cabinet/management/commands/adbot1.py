from django.core.management.base import BaseCommand
import json
from db import get_db_handle as db
from groq import Groq
import time


data = json.load(open('adbot.json'))
GROQ_API_KEY = data['groq_api_key']
client = Groq(api_key=GROQ_API_KEY)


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

        response = client.chat.completions.create(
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
        result = raw if raw in {"yes", "skip"} else "skip"
        if result != "yes":
            return "skip"

        if i < len(batches) - 1:
            time.sleep(120)

    return "yes"


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        while True:
            col = db()['ads']
            ad = col.find_one({'publish': False, "skip": {"$exists": False}})
            if ad:
                result = check_ad_ai(ad.get("photos") or [], ad['info'])
                if result == 'yes':
                    col.update_one({'_id': ad['_id']}, {'$set': {'publish': True}})
                if result == 'skip':
                    col.update_one({'_id': ad['_id']}, {'$set': {'skip': True}})
            else:
                pass
            time.sleep(300)  # Wait for 5 minutes before checking again