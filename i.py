import os
import re
import random
import asyncio
import logging
import requests
from datetime import datetime
from telethon import TelegramClient, events
from telethon.errors import SessionPasswordNeededError

# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class Config:
    API_ID = 28330698  # Pon aquí tu API ID (entero)
    API_HASH = "1603f1253e5d88d6202ef886035bf8fa"  # Pon aquí tu API HASH (string)
    PHONE_NUMBER = "+529903858742"  # Pon tu número con código internacional
    CHANNEL_IDS = ( -1002625078440,)  # Tu canal o canales destino
    IMAGE_PATH = './img.jpg'
    DATA_FILE = './cards_info.txt'
    SESSION_FILE = './barbel23.session'

class CardProcessor:
    CARD_PATTERN = re.compile(
        r'(\b\d{13,19}\b)[^\d](\d{1,2})[^\d](\d{2,4})[^\d]*(\b\d{3,4}\b)'
    )

    def __init__(self):
        self.processed_cards = self._load_processed_cards()

    def _load_processed_cards(self):
        if os.path.exists(Config.DATA_FILE):
            with open(Config.DATA_FILE, "r", encoding="utf-8") as f:
                return {line.split('|')[0].strip() for line in f if line.startswith("CC: ")}
        return set()

    @staticmethod
    def luhn_check(card_number):
        try:
            digits = [int(d) for d in str(card_number) if d.isdigit()]
            if len(digits) < 13 or len(digits) > 19:
                return False

            total = 0
            for i, digit in enumerate(reversed(digits)):
                if i % 2 == 1:
                    digit *= 2
                    digit = digit - 9 if digit > 9 else digit
                total += digit
            return total % 10 == 0
        except Exception as e:
            logger.error(f"Error en validación Luhn: {e}")
            return False

    def extract_card_data(self, text):
        match = self.CARD_PATTERN.search(text)
        if not match:
            return None

        cc, mes, ano, cvv = match.groups()
        mes = mes.zfill(2)
        ano = ano if len(ano) == 4 else f"20{ano}"
        return f"{cc}|{mes}|{ano}|{cvv}"

    @staticmethod
    def generate_extra_info(cc):
        extras = []
        base_cc = cc[:8]
        current_year = datetime.now().year

        for _ in range(4):
            random_part = ''.join(str(random.randint(0, 9)) for _ in range(4))
            masked_cc = f"{base_cc}{random_part}xxxx"
            mes = str(random.randint(1, 12)).zfill(2)
            ano = str(random.randint(current_year % 100, (current_year + 5) % 100)).zfill(2)
            extras.append(f"{masked_cc}|{mes}|{ano}|rnd")
        return extras

class BotHandler:
    def __init__(self):
        self._setup_environment()
        self.client = TelegramClient(
            Config.SESSION_FILE,
            Config.API_ID,
            Config.API_HASH
        )
        self.card_processor = CardProcessor()

    def _setup_environment(self):
        try:
            if os.path.exists(Config.SESSION_FILE):
                os.chmod(Config.SESSION_FILE, 0o600)
            if not os.path.exists(Config.DATA_FILE):
                open(Config.DATA_FILE, 'w').close()
                os.chmod(Config.DATA_FILE, 0o600)
        except Exception as e:
            logger.error(f"Error configurando entorno: {e}")
            raise SystemExit("Error crítico de configuración")

    async def send_to_channels(self, message):
        if not os.path.exists(Config.IMAGE_PATH):
            logger.error("No se encuentra la imagen adjunta")
            return

        for channel_id in Config.CHANNEL_IDS:
            try:
                await self.client.send_file(
                    entity=channel_id,
                    file=Config.IMAGE_PATH,
                    caption=message,
                    parse_mode='HTML'
                )
                await asyncio.sleep(random.uniform(1, 3))
            except Exception as e:
                logger.error(f"Error enviando a canal {channel_id}: {str(e)}")

    @staticmethod
    def get_bin_info(cc):
        try:
            response = requests.get(
                f"https://bins.antipublic.cc/bins/{cc[:6]}",
                timeout=10
            )
            return response.json() if response.status_code == 200 else {}
        except Exception as e:
            logger.error(f"Error API BIN: {e}")
            return {}

    async def handle_message(self, event):
        try:
            card_data = self.card_processor.extract_card_data(event.message.text)
            if not card_data:
                return

            cc, mes, ano, cvv = card_data.split('|')
            if cc in self.card_processor.processed_cards:
                return

            if not self.card_processor.luhn_check(cc):
                logger.warning(f"Tarjeta no válida: {cc}")
                return

            self.card_processor.processed_cards.add(cc)
            bin_info = self.get_bin_info(cc)
            extras = self.card_processor.generate_extra_info(cc)

            message = f"""
✜━━━━━━━━━━━━━━━━━━━━✜
#elbin
[✜] CC: {cc}|{mes}|{ano}|{cvv}
[✜] EXTRAP: {cc[:12]}xxxx|{mes}|{ano}
[✜] CC: {cc}
-----------------------------

[✜] BIN: #{cc[:6]}
[✜] BANK: {bin_info.get('brand', 'Desconocido')}
[✜] DATA: {bin_info.get('bank', 'Desconocido')}
[✜] COUNTRY: {bin_info.get('country_name', 'Desconocido')} {bin_info.get('country_flag', '')}

-----------------------------
[✜] EXTRAS GENERADAS:
""" + '\n'.join([f"[✜] {extra}" for extra in extras[:4]]) + """
✜━━━━━━━━━━━━━━━━━━━━✜
"""
            await self.send_to_channels(message)
            self._save_card_info(cc, mes, ano, cvv, bin_info, extras)

        except Exception as e:
            logger.error(f"Error procesando mensaje: {e}", exc_info=True)

    def _save_card_info(self, cc, mes, ano, cvv, bin_info, extras):
        try:
            with open(Config.DATA_FILE, "a", encoding="utf-8") as f:
                f.write(f"CC: {cc}|{mes}|{ano}|{cvv}\n")
                f.write(f"BIN Info: {bin_info}\n")
                f.write("Extras:\n" + '\n'.join(extras) + "\n\n")
        except Exception as e:
            logger.error(f"Error guardando datos: {e}")

async def main():
    bot = BotHandler()
    try:
        await bot.client.start(Config.PHONE_NUMBER)
        logger.info("Sesión iniciada correctamente")
        bot.client.add_event_handler(bot.handle_message, events.NewMessage)
        await bot.client.run_until_disconnected()
    except SessionPasswordNeededError:
        logger.error("Se requiere autenticación en dos pasos")
    except Exception as e:
        logger.error(f"Error crítico: {e}", exc_info=True)
    finally:
        await bot.client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())