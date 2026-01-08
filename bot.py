import discord
from discord.ext import commands
from discord import app_commands
import json
import os
from datetime import datetime
import random
import io
from PIL import Image, ImageDraw, ImageFont
import matplotlib.font_manager as fm

with open("config.json", encoding="utf-8") as f:
    config = json.load(f)

intents = discord.Intents.default()
intents.voice_states = True
intents.guilds = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

STATS_FILE = 'stat.json'
SESSIONS_FILE = 'sessions.json'
TEMPLATE_PATH = "ПРОФИЛЬ.png" 
MESSAGES_FILE = 'messages.json'

if os.path.exists(MESSAGES_FILE):
    with open(MESSAGES_FILE, 'r') as f:
        message_counts = json.load(f)
else:
    message_counts = {}

# Загрузка статистики
if os.path.exists(STATS_FILE):
    with open(STATS_FILE, 'r') as f:
        voice_stats = json.load(f)
else:
    voice_stats = {}

# Загрузка текущих голосовых сессий
if os.path.exists(SESSIONS_FILE):
    with open(SESSIONS_FILE, 'r') as f:
        raw_sessions = json.load(f)
        voice_start_times = {uid: datetime.fromisoformat(ts) for uid, ts in raw_sessions.items()}
else:
    voice_start_times = {}

# Функция сохранения активных голосовых сессий
def save_sessions():
    with open(SESSIONS_FILE, 'w') as f:
        json.dump({uid: ts.isoformat() for uid, ts in voice_start_times.items()}, f)

@bot.event
async def on_ready():
    try:
        synced = await bot.tree.sync()
        print(f"Синхронизировано {len(synced)} слеш-команд")
    except Exception as e:
        print(f"Ошибка при синхронизации команд: {e}")

    print(f"Бот запущен как {bot.user}")

    # Обновление времени для уже находящихся в голосе
    now = datetime.utcnow()
    for guild in bot.guilds:
        for channel in guild.voice_channels:
            for member in channel.members:
                user_id = str(member.id)

                if user_id in voice_start_times:
                    prev_start = voice_start_times[user_id]
                    duration = (now - prev_start).total_seconds()
                    voice_stats[user_id] = voice_stats.get(user_id, 0) + duration
                    print(f"Обновлено время {member.display_name} на {int(duration)} секунд.")

                # Устанавливаем новое время старта
                voice_start_times[user_id] = now

    # Сохраняем изменения
    with open(STATS_FILE, 'w') as f:
        json.dump(voice_stats, f)
    save_sessions()

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    user_id = str(message.author.id)
    message_counts[user_id] = message_counts.get(user_id, 0) + 1

    with open(MESSAGES_FILE, 'w') as f:
        json.dump(message_counts, f)

    await bot.process_commands(message) 

@bot.event
async def on_voice_state_update(member, before, after):
    user_id = str(member.id)

    # Вход в голосовой канал
    if before.channel is None and after.channel is not None:
        voice_start_times[user_id] = datetime.utcnow()
        save_sessions()

    # Выход из голосового канала
    elif before.channel is not None and after.channel is None:
        start_time = voice_start_times.pop(user_id, None)
        if start_time:
            duration = (datetime.utcnow() - start_time).total_seconds()
            voice_stats[user_id] = voice_stats.get(user_id, 0) + duration

            with open(STATS_FILE, 'w') as f:
                json.dump(voice_stats, f)
            save_sessions()

@bot.tree.command(name="онлайн", description="Показать сколько пользователь провёл в голосовых каналах")
@app_commands.describe(member="Участник, для которого показать статистику")
async def voice_time(interaction: discord.Interaction, member: discord.Member = None):
    await interaction.response.defer()
    member = member or interaction.user
    user_id = str(member.id)

    total_seconds = voice_stats.get(user_id, 0)

    if member.voice and member.voice.channel:
        start_time = voice_start_times.get(user_id)
        if start_time:
            now = datetime.utcnow()
            total_seconds += (now - start_time).total_seconds()

    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    secs = int(total_seconds % 60)

    embed = discord.Embed(
        title="Голосовая активность",
        description=f"**{member.display_name}** провёл в голосовых каналах:",
        color=discord.Color.blue()
    )
    embed.add_field(name="Общее время", value=f"{hours}ч {minutes}м", inline=False)
    embed.set_thumbnail(url=member.display_avatar.url)

    await interaction.followup.send(embed=embed)

@bot.tree.command(name="топ", description="Показать топ пользователей по времени в голосовых каналах")
async def cmd_топ(interaction: discord.Interaction):
    await interaction.response.defer()

    if not voice_stats:
        await interaction.followup.send("Нет данных для отображения топа.", ephemeral=True)
        return

    топ = sorted(voice_stats.items(), key=lambda x: x[1], reverse=True)[:10]

    embed = discord.Embed(
        title="🏆 Топ пользователей по времени в голосовых каналах",
        color=discord.Color.gold()
    )

    for позиция, (user_id, seconds) in enumerate(топ, start=1):
        member = interaction.guild.get_member(int(user_id))
        name = member.display_name if member else f"Пользователь {user_id}"

        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)

        embed.add_field(name=f"{позиция}. {name}", value=f"{hours}ч {minutes}м {secs}с", inline=False)

    await interaction.followup.send(embed=embed)

@bot.tree.command(name="очистить", description="Очистить заданное количество сообщений")
@app_commands.describe(количество="Количество сообщений для удаления")
async def cmd_очистить(interaction: discord.Interaction, количество: int):
    if количество <= 0:
        await interaction.response.send_message("Введите положительное число.", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)
    удалено = await interaction.channel.purge(limit=количество + 1)
    await interaction.followup.send(f"Удалено сообщений: {len(удалено)-1}", ephemeral=True)

@bot.tree.command(name="рандом", description="Сгенерировать случайное число")
@app_commands.describe(минимум="Минимальное число", максимум="Максимальное число")
async def cmd_рандом(interaction: discord.Interaction, минимум: int = 1, максимум: int = 100):
    if минимум > максимум:
        await interaction.response.send_message("Минимум не может быть больше максимума.", ephemeral=True)
        return
    число = random.randint(минимум, максимум)
    await interaction.response.send_message(f"Случайное число: **{число}**", ephemeral=True)

@bot.tree.command(name="помощь", description="Показать список команд")
async def cmd_помощь(interaction: discord.Interaction):
    текст = (
        "/онлайн — показать ваше время в голосовых каналах\n"
        "/очистить <количество> — удалить сообщения\n"
        "/рандом <мин> <макс> — случайное число\n"
        "/топ  —  показать топ времени всех участников\n"
        "/профиль —  показать профиль пользователя \n"
    )
    await interaction.response.send_message(текст, ephemeral=True)

async def generate_profile_image(member: discord.Member, total_seconds: float, message_count: int) -> discord.File:
    import io
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    import matplotlib.font_manager as fm

    # ===== ОСНОВА =====
    base = Image.open(TEMPLATE_PATH).convert("RGBA")
    img_width, img_height = base.size

    # ===== ВРЕМЯ В ГОЛОСЕ =====
    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    time_str = f"{hours}ч {minutes}м"

    # ===== ШРИФТ =====
    font_path = fm.findfont(fm.FontProperties(family='DejaVu Sans'))
    font_voice = ImageFont.truetype(font_path, size=110)
    font_small = ImageFont.truetype(font_path, size=22)

    




    # ===== КООРДИНАТЫ ТЕКСТА =====
    text_x = img_width - 3000
    text_y = img_height - 460

    # ===== СЛОЙ СВЕЧЕНИЯ =====
    glow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)

    # Несколько мягких слоёв
    for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2), (0, 0)]:
        glow_draw.text(
            (text_x + dx, text_y + dy),
            time_str,
            font=font_voice,
            fill=(120, 200, 255, 90)  # нежный голубой glow
        )

    # Размытие свечения
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=8))

    # Накладываем свечение
    base = Image.alpha_composite(base, glow_layer)

    # ===== ОСНОВНОЙ ТЕКСТ =====
    draw = ImageDraw.Draw(base)
    draw.text(
        (text_x, text_y),
        time_str,
        font=font_voice,
        fill=(235, 245, 255)
    )

    # ===== СООБЩЕНИЯ (ПОД ЛОТОСОМ) =====
    LOTUS_X = 915
    LOTUS_Y = 685

    draw.text(
        (LOTUS_X + 45, LOTUS_Y - 14),
        str(message_count),
        font=font_small,
        fill=(220, 240, 255)
    )

    # ===== СОХРАНЕНИЕ =====
    buffer = io.BytesIO()
    base.save(buffer, format="PNG")
    buffer.seek(0)

    return discord.File(buffer, filename="profile.png")


@bot.tree.command(name="профиль", description="Показать профиль с аватаром, голосовым временем и сообщениями")
@app_commands.describe(member="Участник, для которого показать профиль")
async def cmd_профиль(interaction: discord.Interaction, member: discord.Member = None):
    await interaction.response.defer()
    member = member or interaction.user
    user_id = str(member.id)    

    total_seconds = voice_stats.get(user_id, 0)

    if member.voice and member.voice.channel:
        start_time = voice_start_times.get(user_id)
        if start_time:
            now = datetime.utcnow()
            total_seconds += (now - start_time).total_seconds()

    
    message_count = message_counts.get(user_id, 0)

    profile_image = await generate_profile_image(member, total_seconds, message_count)
    await interaction.followup.send(file=profile_image)



if __name__ == "__main__":
    bot.run(config["token"])
