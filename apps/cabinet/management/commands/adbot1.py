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

    content: list[dict] = [{"type": "text", "text": prompt}]
    
    if image_urls:
        for url in image_urls:
            content.append({"type": "image_url", "image_url": {"url": 'https://korshiles.kz/'+url}})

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
    return raw if raw in {"yes", "skip"} else "skip"


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        while True:
            col = db()['ads']
            ad = col.find_one({'publish': False, "skip": {"$exists": False}})
            if ad:
                #print(ad)
                result = check_ad_ai(ad['photos'], ad['info'])
                if result == 'yes':
                    col.update_one({'_id': ad['_id']}, {'$set': {'publish': True}})
                if result == 'skip':
                    col.update_one({'_id': ad['_id']}, {'$set': {'skip': True}})
            else:
                pass
            time.sleep(300)  # Wait for 5 minutes before checking again