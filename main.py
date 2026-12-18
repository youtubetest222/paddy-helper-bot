import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from config import Config, load_config
from handlers import router

logging.basicConfig(
level=logging.INFO,
format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("paddy")

async def on_startup(bot: Bot, config: Config) -> None:
if config.webhook_base_url:
webhook_url = f"{config.webhook_base_url}{config.webhook_path}"
await bot.set_webhook(
url=webhook_url,
secret_token=config.webhook_secret,
drop_pending_updates=True,
)
logger.info("Webhook установлен: %s", webhook_url)
else:
await bot.delete_webhook(drop_pending_updates=False)
logger.info("Запуск в режиме polling")

async def on_shutdown(bot: Bot, config: Config) -> None:
if config.webhook_base_url:
await bot.delete_webhook(drop_pending_updates=False)
await bot.session.close()
logger.info("Сессия бота закрыта")

async def healthcheck(_request: web.Request) -> web.Response:
return web.Response(text="ok")

def run_webhook(bot: Bot, dp: Dispatcher, config: Config) -> None:
app = web.Application()
app.router.add_get("/health", healthcheck)

webhook_requests_handler = SimpleRequestHandler(
    dispatcher=dp,
    bot=bot,
    secret_token=config.webhook_secret,
)
webhook_requests_handler.register(app, path=config.webhook_path)
setup_application(app, dp, bot=bot)

web.run_app(app, host=config.host, port=config.port)
async def run_polling(bot: Bot, dp: Dispatcher, config: Config) -> None:
await on_startup(bot, config)
try:
await dp.start_polling(bot)
finally:
await on_shutdown(bot, config)

def main() -> None:
config = load_config()
bot = Bot(
token=config.bot_token,
default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher()
dp["config"] = config
dp.include_router(router)

dp.startup.register(on_startup)
dp.shutdown.register(on_shutdown)

if config.webhook_base_url:
    run_webhook(bot, dp, config)
else:
    asyncio.run(run_polling(bot, dp, config))
if name == "main":
main()
