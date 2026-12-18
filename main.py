import asyncio
import logging
 
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
 
from config import Config, load_config
from handlers import router
 
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("paddy-helper-bot")
 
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
        logger.warning(
            "WEBHOOK_BASE_URL / RENDER_EXTERNAL_URL не задан — webhook не установлен"
        )
 
async def on_shutdown(bot: Bot, config: Config) -> None:
    if config.webhook_base_url:
        await bot.delete_webhook(drop_pending_updates=False)
    await bot.session.close()
    logger.info("Бот остановлен")
 
async def health_handler(_request: web.Request) -> web.Response:
    return web.Response(text="ok")
 
def create_app(config: Config) -> web.Application:
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)
 
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
 
    app = web.Application()
    app["config"] = config
    app.router.add_get("/health", health_handler)
 
    webhook_requests_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=config.webhook_secret,
    )
    webhook_requests_handler.register(app, path=config.webhook_path)
    setup_application(app, dp, bot=bot, config=config)
 
    return app
 
def main() -> None:
    config = load_config()
    app = create_app(config)
    web.run_app(app, host=config.host, port=config.port)
 
if __name__ == "__main__":
    main()
 
