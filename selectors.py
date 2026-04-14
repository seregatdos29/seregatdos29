"""
🎯 SELECTORS — Все CSS/XPath селекторы Avito в одном месте.
Если Avito поменяет вёрстку — меняем ТОЛЬКО ЗДЕСЬ.
"""


class AvitoSelectors:
    """🎯 Селекторы Avito (Desktop версия)"""

    # ── ГЛАВНАЯ СТРАНИЦА ──────────────────────────
    LOGO = "a[data-marker='header/logo']"
    SEARCH_INPUT = "input[data-marker='search-form/suggest']"
    SEARCH_BUTTON = "button[data-marker='search-form/submit-button']"
    CATEGORY_LIST = "[data-marker='top-rubricator/list']"

    # ── АВТОРИЗАЦИЯ ───────────────────────────────
    LOGIN_BUTTON = "a[data-marker='header/login-button'], [data-marker='header/entrance-button']"
    LOGIN_PHONE_INPUT = "input[data-marker='phone-input/input'], input[type='tel'], input[inputmode='tel']"
    LOGIN_SUBMIT = "button[data-marker='phone-input/submit'], button[type='submit']"
    LOGIN_CODE_INPUT = "input[data-marker='code-input/input'], input[type='tel'][maxlength='4']"
    LOGIN_CODE_SUBMIT = "button[data-marker='code-input/submit']"

    # Альтернативные (если основные не сработают)
    LOGIN_BUTTON_ALT = "//button[contains(text(), 'Вход')]"
    LOGIN_PHONE_ALT = "//input[@type='tel']"
    LOGIN_SUBMIT_ALT = "//button[contains(text(), 'Продолжить')]"
    LOGIN_CODE_ALT = "//input[@data-marker='code-input/input']"

    # ── ПРОФИЛЬ ───────────────────────────────────
    PROFILE_LINK = "a[href*='/profile'], [data-marker='header/username']"
    PROFILE_AVATAR = "[data-marker='header/avatar']"
    PROFILE_NAME = "[data-marker='profile/title']"
    MY_ADS_LINK = "a[href*='/profile/items']"
    MY_MESSAGES_LINK = "a[href*='/profile/messenger']"
    SETTINGS_LINK = "a[href*='/profile/settings']"

    # ── ЛИСТИНГ ОБЪЯВЛЕНИЙ ────────────────────────
    LISTING_ITEM = "[data-marker='item']"
    LISTING_TITLE = "[data-marker='item-title']"
    LISTING_PRICE = "[data-marker='item-price']"
    LISTING_LINK = "[data-marker='item-title'] a, [itemprop='url']"
    LISTING_IMAGE = "[data-marker='item-photo']"

    # ── СТРАНИЦА ОБЪЯВЛЕНИЯ ───────────────────────
    AD_TITLE = "[data-marker='item-view/title-info']"
    AD_PRICE = "[data-marker='item-view/item-price']"
    AD_DESCRIPTION = "[data-marker='item-view/item-description']"
    AD_SELLER = "[data-marker='seller-info/name']"
    AD_PHONE_BUTTON = "[data-marker='item-phone-button/card']"
    AD_MESSAGE_BUTTON = "[data-marker='messenger/input']"
    AD_FAVORITE_BUTTON = "[data-marker='favorite-button']"
    AD_SHARE_BUTTON = "[data-marker='share-button']"
    AD_PHOTOS = "[data-marker='image-frame/image-wrapper']"

    # ── МЕССЕНДЖЕР ────────────────────────────────
    CHAT_LIST = "[data-marker='messenger/chat-list']"
    CHAT_ITEM = "[data-marker='messenger/channel']"
    CHAT_INPUT = "[data-marker='messenger/input']"
    CHAT_SEND_BUTTON = "[data-marker='messenger/submit']"
    CHAT_MESSAGE = "[data-marker='messenger/message']"
    CHAT_UNREAD_BADGE = "[data-marker='messenger/unread-counter']"

    # ── СОЗДАНИЕ ОБЪЯВЛЕНИЯ ───────────────────────
    POST_AD_BUTTON = "a[href*='/additem'], [data-marker='header/add-item-button']"
    POST_CATEGORY_SELECT = "[data-marker='category-select']"
    POST_TITLE_INPUT = "input[data-marker='add-form/title']"
    POST_DESCRIPTION_INPUT = "textarea[data-marker='add-form/description']"
    POST_PRICE_INPUT = "input[data-marker='add-form/price']"
    POST_PHOTO_UPLOAD = "input[type='file']"
    POST_SUBMIT_BUTTON = "button[data-marker='add-form/submit']"

    # ── КАПЧА / БЛОКИРОВКА ────────────────────────
    CAPTCHA_FRAME = "iframe[src*='captcha'], iframe[src*='challenge']"
    CAPTCHA_IMAGE = "img[src*='captcha']"
    CAPTCHA_INPUT = "input[name*='captcha']"
    BLOCK_MESSAGE = "[data-marker='block-message']"
    SUSPICIOUS_ACTIVITY = "//div[contains(text(), 'подозрительная активность')]"
    PHONE_VERIFY_REQUEST = "//div[contains(text(), 'подтвердите номер')]"

    # ── НАВИГАЦИЯ ─────────────────────────────────
    PAGINATION_NEXT = "[data-marker='pagination-button/nextPage']"
    PAGINATION_PREV = "[data-marker='pagination-button/prevPage']"
    BREADCRUMBS = "[data-marker='breadcrumbs']"

    # ── УВЕДОМЛЕНИЯ / ПОПАПЫ ──────────────────────
    COOKIE_BANNER = "[data-marker='cookie-banner']"
    COOKIE_ACCEPT = "[data-marker='cookie-banner/accept']"
    POPUP_CLOSE = "[data-marker='popup/close'], .popup-close"
    NOTIFICATION_POPUP = "[data-marker='notifications']"


class AvitoUrls:
    """🌐 URL-адреса Avito"""

    BASE = "https://www.avito.ru"
    LOGIN = "https://www.avito.ru/login"
    PROFILE = "https://www.avito.ru/profile"
    MY_ADS = "https://www.avito.ru/profile/items"
    MESSENGER = "https://www.avito.ru/profile/messenger"
    SETTINGS = "https://www.avito.ru/profile/settings"
    ADD_ITEM = "https://www.avito.ru/additem"

    # Категории (общие и региональные примеры)
    MOTO = "https://www.avito.ru/rossiya/mototehnika"
    PITBIKES = "https://www.avito.ru/rossiya/mototehnika/pitbajki"
    QUADS = "https://www.avito.ru/rossiya/mototehnika/kvadrotsikly"
    MOTORCYCLES = "https://www.avito.ru/rossiya/mototehnika/mototsikly_i_mopedy"

    # Региональные (часто актуально)
    MOTO_MOSCOW = "https://www.avito.ru/moskva/mototehnika"
    MOTO_SPB = "https://www.avito.ru/sankt-peterburg/mototehnika"

    # Для прогрева — внешние сайты и ключевые категории/поисковые страницы Avito
    WARMUP_SITES = [
        "https://www.google.com/search?q=мотоциклы+купить",
        "https://www.yandex.ru/search/?text=мотоциклы+цена",
        "https://www.youtube.com/results?search_query=мотоциклы+обзор",
        "https://ru.wikipedia.org/wiki/Мотоцикл",
        "https://www.drom.ru/moto/",
        "https://moto.auto.ru/",
        "https://www.2gis.ru/",
    ]

    WARMUP_AVITO = [
        "https://www.avito.ru/",
        "https://www.avito.ru/rossiya/mototehnika",
        "https://www.avito.ru/rossiya/mototehnika/pitbajki",
        "https://www.avito.ru/rossiya/mototehnika/kvadrotsikly",
        "https://www.avito.ru/rossiya/zapchasti_i_aksessuary",
        # региональные/альтернативные страницы:
        "https://www.avito.ru/moskva/mototehnika",
        "https://www.avito.ru/sankt-peterburg/mototehnika",
        # поисковые шаблоны (пример)
        "https://www.avito.ru/all?q=питбайк",
        "https://www.avito.ru/all?q=питбайк+125",
    ]