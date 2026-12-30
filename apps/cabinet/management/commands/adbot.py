from django.core.management.base import BaseCommand
from telethon import TelegramClient, events
import json
from google import genai
from apps.main.ads import insert_ad, resolve_place
from groq import Groq
from io import BytesIO
import asyncio


data = json.load(open('adbot.json'))
API_ID = data['api_id']
API_HASH = data['api_hash']
GEMINI_API_KEY = data['gemini_api_key']
GROQ_API_KEY = data['groq_api_key']

# Можно указывать username (например, 'pythontext') или ID каналов (-100xxxxxxxxx)
CHANNELS_TO_LISTEN = [
    -1001365122823, 
    -1002909230162,
]

# Создаем клиента. При первом запуске скрипт попросит ввести номер телефона и код из Telegram
client = TelegramClient('session_listener', API_ID, API_HASH)

client_gemini = genai.Client(api_key=GEMINI_API_KEY)
client_groq = Groq(api_key=GROQ_API_KEY)

# Одиночные сообщения
@client.on(events.NewMessage(chats=CHANNELS_TO_LISTEN))
async def handler(event):
    if event.message.grouped_id is not None:
        return
    
    message_text = event.message.message
    if message_text:
        if event.message.photo:
            await gemini(message_text, event.message)
        else:
            await gemini(message_text)


# Альбомные сообщения
@client.on(events.Album(chats=CHANNELS_TO_LISTEN))
async def album_handler(event):
    message_text = event.text
    if message_text:
        await gemini(message_text, event.messages)


async def gemini(message_text, photo=None):
    contents="""Посмотри нижний текст. Если это объявление на подселение в Алматы и есть контактный номер телефона, тогда верни мне json с следующими полями:
            1) "type": если это "ищу на подселение" тогда значение "ad_look", а если "пойду на подселение" тогда значение "ad_go". Если трудно понять ставь ad_look.
            2) "district": Алатауский "101", Алмалинский "102", Ауэзовский "103", Бостандыкский "104", Жетысуский "105", Медеуский "106", Наурызбайский "107", Турксибский "108". Если трудно понять оставь пустым.
            3) "address": попробуй вытащить адрес в виде текста, если не получается оставь пустым.
            4) "contact": вытащи номер телефона в формате 77XXXXXXXXX. Только 11 цифр и всегда должен начинаться на 7. Это обязательно должно быть в объявлении, если не получается найти, тогда не возвращай json.
            Все значения string.""" + "\n\n" + str(message_text)
    try:
        # Gemini
        """
        response = client_gemini.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=contents,
        )
        ad_data = response.text
        """

        # Groq
        chat_completion = client_groq.chat.completions.create(
            messages=[
                {
                    "role": "user",
                    "content": contents,
                }
            ],
            model="openai/gpt-oss-120b",
        )
        ad_data = chat_completion.choices[0].message.content

        #print(type(ad_data))
        #print(ad_data)
        clean_json = ad_data.replace("```json", "").replace("```", "").strip()
        data = json.loads(clean_json)
        #print("json успешно создан")
        
        # Create ad
        await create_ad(data, message_text, photo)

    except Exception as e:
        print(f"An unexpected error occurred: {e}")


async def create_ad(data, message_text, photo):
    # Бот слушает только каналы по Алматы, поэтому город всегда "1"
    place = resolve_place(data['type'], '1', data.get('district'))
    if not place:
        raise ValueError(f"Неизвестный тип объявления: {data['type']}")

    # Скачиваем в память, чтобы не оставлять временные .jpg на диске
    files = []
    for message in photo if isinstance(photo, list) else [photo]:
        if getattr(message, "photo", None):
            raw_bytes = await client.download_media(message, file=bytes)
            if raw_bytes:
                files.append(BytesIO(raw_bytes))

    await asyncio.to_thread(
        insert_ad,
        author=data['contact'],
        place=place,
        address=data.get('address', ''),
        info=str(message_text),
        contact=data['contact'],
        files=files,
    )


async def main():
    #print("Бот запущен и слушает указанные каналы...")
    await client.run_until_disconnected()


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        with client:
            client.loop.run_until_complete(main())