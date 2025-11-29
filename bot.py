import discord
from discord import app_commands
from discord.ext import commands
import json
import os
import aiohttp
import asyncio
from googleapiclient.discovery import build
from dotenv import load_dotenv

load_dotenv()

# -----------------------------------
# LOAD + SAVE CONFIG
# -----------------------------------

CONFIG_FILE = "youtube_config.json"

def save_config(data):
    with open(CONFIG_FILE, "w") as f:
        json.dump(data, f, indent=4)

def load_config():
    if not os.path.exists(CONFIG_FILE):
        return {}
    with open(CONFIG_FILE, "r") as f:
        return json.load(f)


# -----------------------------------
# MAIN BOT SETUP
# -----------------------------------

TOKEN = os.getenv("TOKEN")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

intents = discord.Intents.all()
bot = commands.Bot(command_prefix="/", intents=intents)
config = load_config()


# -----------------------------------
# YouTube Notifier Class
# -----------------------------------

class YouTubeNotifier:
    def __init__(self):
        self.api_key = YOUTUBE_API_KEY
        self.config = config
        self.last_video = None

    async def convert_username_to_id(self, username):
        url = f"https://www.googleapis.com/youtube/v3/channels?part=id&forUsername={username}&key={self.api_key}"

        async with aiohttp.ClientSession() as session:
            async with session.get(url) as r:
                data = await r.json()
                try:
                    return data["items"][0]["id"]
                except:
                    return None

    async def get_latest_video(self):
        if "channel_id" not in self.config:
            return None, None

        youtube = build("youtube", "v3", developerKey=self.api_key)
        req = youtube.search().list(
            part="snippet",
            channelId=self.config["channel_id"],
            order="date",
            maxResults=1
        )
        res = req.execute()

        video = res["items"][0]
        video_id = video["id"]["videoId"]
        video_title = video["snippet"]["title"]
        return video_id, video_title

    async def notifier_loop(self):
        await bot.wait_until_ready()

        while True:
            try:
                if "discord_channel" in self.config:
                    channel = bot.get_channel(int(self.config["discord_channel"]))
                else:
                    await asyncio.sleep(15)
                    continue

                video_id, title = await self.get_latest_video()

                if video_id and self.last_video != video_id:
                    self.last_video = video_id

                    embed = discord.Embed(
                        title="📢 New YouTube Upload!",
                        description=f"**{title}**",
                        color=discord.Color.green()
                    )
                    embed.add_field(name="Watch Now", value=f"https://youtu.be/{video_id}")
                    embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1384/1384060.png")

                    await channel.send(embed=embed)

            except Exception as e:
                print("YouTube Error:", e)

            await asyncio.sleep(60)


yt = YouTubeNotifier()


# -----------------------------------
# SLASH COMMAND: /set-youtube
# -----------------------------------

@bot.tree.command(name="set-youtube", description="Setup YouTube notifications")
@app_commands.checks.has_permissions(administrator=True)
async def set_youtube(
    interaction: discord.Interaction,
    youtube_username: str,
    channel: discord.TextChannel
):
    await interaction.response.defer(ephemeral=True)

    channel_id = await yt.convert_username_to_id(youtube_username)

    if not channel_id:
        return await interaction.followup.send("❌ Invalid YouTube username. Try again.")

    new_config = {
        "channel_id": channel_id,
        "discord_channel": channel.id
    }
    save_config(new_config)
    yt.config = new_config

    await interaction.followup.send(
        f"✅ YouTube notifications enabled!\n"
        f"📺 **Channel:** {youtube_username}\n"
        f"📢 **Sending to:** {channel.mention}"
    )


# -----------------------------------
# ON READY
# -----------------------------------

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    try:
        await bot.tree.sync()
        print("Slash commands synced.")
    except Exception as e:
        print("Command Sync Error:", e)

    bot.loop.create_task(yt.notifier_loop())


# -----------------------------------
# RUN BOT
# -----------------------------------

bot.run(TOKEN)