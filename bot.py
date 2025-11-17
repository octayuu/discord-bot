import discord
from discord.ext import commands, tasks
import requests
import re
import os

# -------------------------
# CONFIG seguro con variables de entorno
# -------------------------
TOKEN = os.environ.get('DISCORD_TOKEN')        # <- en Railway Environment
WEBHOOK_URL = os.environ.get('WEBHOOK_URL')    # <- en Railway Environment
CHECK_INTERVAL = int(os.environ.get('CHECK_INTERVAL', 30))  # segundos entre chequeos
# -------------------------

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

current_item_id: str | None = None
last_price = None
is_checking = False

def extract_item_id(url: str) -> str | None:
    m = re.search(r"/catalog/(\d+)", url)
    return m.group(1) if m else None

def get_price(item_id: str):
    try:
        resale_url = f"https://economy.roblox.com/v1/assets/{item_id}/resale-data"
        r = requests.get(resale_url, timeout=6)
        if r.status_code == 200:
            data = r.json()
            lowest = data.get("lowestResalePrice")
            if lowest is not None:
                return int(lowest)
        details_url = f"https://catalog.roblox.com/v1/catalog/items/{item_id}/details"
        r2 = requests.get(details_url, timeout=6)
        if r2.status_code == 200:
            data2 = r2.json()
            if isinstance(data2, dict) and "data" in data2 and isinstance(data2["data"], list) and len(data2["data"])>0:
                entry = data2["data"][0]
                if "price" in entry and entry["price"] is not None:
                    return int(entry["price"])
                if "originalPrice" in entry and entry["originalPrice"] is not None:
                    return int(entry["originalPrice"])
            if "price" in data2 and data2["price"] is not None:
                return int(data2["price"])
            if "originalPrice" in data2 and data2["originalPrice"] is not None:
                return int(data2["originalPrice"])
        return None
    except Exception as e:
        print("Error al obtener precio:", e)
        return None

def send_webhook(msg: str):
    try:
        if not WEBHOOK_URL:
            print("WEBHOOK_URL no configurado. Mensaje:", msg)
            return
        requests.post(WEBHOOK_URL, json={"content": msg}, timeout=6)
    except Exception as e:
        print("Error enviando webhook:", e)

@bot.command(name="analize")
async def analize(ctx, item_url: str):
    global current_item_id, last_price, is_checking

    if is_checking:
        await ctx.send("Ya estoy analizando un artículo. Usa `!stop` primero si quieres cambiar.")
        return

    item_id = extract_item_id(item_url)
    if not item_id:
        await ctx.send("URL inválida. Debes pegar la URL del catálogo (ej: https://www.roblox.com/catalog/123456789/Nombre).")
        return

    price = get_price(item_id)
    if price is None:
        await ctx.send("No pude obtener el precio del ítem. Asegúrate de que la URL sea correcta.")
        return

    current_item_id = item_id
    last_price = price
    is_checking = True
    check_price.start()
    await ctx.send(f"✅ Empezando monitoreo del ítem `{item_id}`. Precio inicial: **{price} Robux**.\nEnvios: sólo cuando haya cambios.")

@bot.command(name="stop")
async def stop(ctx):
    global is_checking, current_item_id, last_price
    if not is_checking:
        await ctx.send("No hay ningún monitoreo en curso.")
        return

    check_price.cancel()
    is_checking = False
    current_item_id = None
    last_price = None
    await ctx.send("🛑 Monitoreo detenido.")

@tasks.loop(seconds=CHECK_INTERVAL)
async def check_price():
    global last_price, is_checking, current_item_id

    if not current_item_id:
        return

    price = get_price(current_item_id)
    if price is None:
        print("Advertencia: no se obtuvo precio en este ciclo.")
        return

    if last_price is None:
        last_price = price
        return

    if price != last_price:
        direction = "🔻 BAJÓ" if price < last_price else "🔺 SUBIÓ"
        msg = (
            f"📢 **CAMBIO DETECTADO**\n"
            f"{direction}\n"
            f"Antes: **{last_price} R$** → Ahora: **{price} R$**\n"
            f"https://www.roblox.com/catalog/{current_item_id}"
        )
        send_webhook(msg)
        print("Cambio detectado y enviado:", msg)
        last_price = price

@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user}. Listo para usar !analize <url> y !stop")

if __name__ == "__main__":
    if not TOKEN:
        print("ERROR: configura DISCORD_TOKEN en las variables de entorno antes de ejecutar.")
    else:
        bot.run(TOKEN)

